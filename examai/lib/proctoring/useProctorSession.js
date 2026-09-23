"use client";

/**
 * Client-side proctoring: vision in the browser, summaries to the server.
 *
 * MediaPipe runs on the candidate's own machine at camera framerate, and the
 * only thing that ever leaves the device is a ten-second summary — how long a
 * face was absent, how long gaze sat off-screen, how many faces were in frame.
 * No video, no stills. That is a privacy position (webcam frames of a student
 * are biometric data and shipping them to a server creates an obligation
 * nobody wants) and an engineering one (a hall of sixty candidates streaming
 * video needs bandwidth a campus network does not have, and detection is more
 * accurate at 30fps locally than on whatever survives the upload).
 *
 * The server decides what counts as an anomaly. This module reports raw
 * durations and nothing else — it never sends "I cheated" or even "this looks
 * suspicious", because it is running on the machine of the person being
 * invigilated and cannot be trusted to make that judgement. Thresholds,
 * weights and the suspicion score all live server-side.
 *
 * MediaPipe is loaded from a CDN at runtime rather than bundled. If the load
 * fails the sitting continues with browser-behaviour monitoring only, and the
 * status says so — an exam must not become unsittable because a CDN is
 * unreachable, but the candidate and the examiner should both know that the
 * camera half stopped working rather than quietly seeing a clean log.
 */

import { useCallback, useEffect, useRef, useState } from "react";

const BEAT_INTERVAL_MS = 10_000;
const VISION_CDN = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.0.1";
const VISION_BUNDLE = `${VISION_CDN}/vision_bundle.mjs`;
const FACE_LANDMARKER_MODEL =
  "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";

/** Horizontal iris offset past this reads as looking away from the screen. */
const GAZE_OFF_RATIO = 0.23;

/** MediaPipe refined-landmark indices for the iris centres and eye corners. */
const LEFT_IRIS = 468;
const RIGHT_IRIS = 473;
const LEFT_EYE_OUTER = 33;
const LEFT_EYE_INNER = 133;
const RIGHT_EYE_INNER = 362;
const RIGHT_EYE_OUTER = 263;

function newConnectionId() {
  // Long enough to satisfy the server's 8-character floor and to make two
  // browsers colliding on one id implausible.
  return `conn-${Math.random().toString(36).slice(2, 10)}${Date.now().toString(36)}`;
}

/**
 * Estimate whether the candidate is looking at the screen.
 *
 * Uses the iris centre's horizontal position between the two eye corners. A
 * ratio near 0.5 is centred; far from it means the eyes are turned. This is
 * deliberately a coarse signal — it is weighted lowest of all the flags on the
 * server precisely because people look away to think, and a confident gaze
 * tracker built on a laptop webcam would be a confident liar.
 */
function gazeIsOffScreen(landmarks) {
  if (!landmarks || landmarks.length < 478) return false;

  const ratioFor = (iris, inner, outer) => {
    const irisX = landmarks[iris].x;
    const innerX = landmarks[inner].x;
    const outerX = landmarks[outer].x;
    const span = Math.abs(outerX - innerX);
    if (span < 1e-6) return 0.5;
    return Math.abs(irisX - Math.min(innerX, outerX)) / span;
  };

  const left = ratioFor(LEFT_IRIS, LEFT_EYE_INNER, LEFT_EYE_OUTER);
  const right = ratioFor(RIGHT_IRIS, RIGHT_EYE_INNER, RIGHT_EYE_OUTER);
  const mean = (left + right) / 2;

  return Math.abs(mean - 0.5) > GAZE_OFF_RATIO;
}

export function useProctorSession({
  examId,
  enabled = true,
  demo = false,
  socketToken = null,
  onWarning,
}) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const socketRef = useRef(null);
  const landmarkerRef = useRef(null);
  const rafRef = useRef(null);
  // Filled on first use inside an effect rather than at useRef(...) — calling
  // Math.random() during render makes the component impure, and React is
  // entitled to render twice.
  const connectionIdRef = useRef(null);

  // Counters accumulated between beats and cleared on each send. In a ref
  // rather than state because they change every animation frame and re-render
  // sixty times a second would be the most expensive thing on the page.
  const countersRef = useRef({
    faceAbsentMs: 0,
    gazeOffMs: 0,
    maxFaces: 1,
    tabHiddenMs: 0,
    blurCount: 0,
    fullscreenExited: false,
  });

  const consecutiveRef = useRef({
    absent: 0,
    multi: 0,
    gaze: 0,
    fired: {},
  });

  const lastFrameRef = useRef(null);
  const hiddenSinceRef = useRef(null);

  const ensureConnectionId = () => {
    if (!connectionIdRef.current) connectionIdRef.current = newConnectionId();
    return connectionIdRef.current;
  };

  const [status, setStatus] = useState({
    connected: false,
    visionReady: false,
    facePresent: true,
    faceCount: 1,
    gazeOnScreen: true,
    suspicionScore: 0,
    violations: 0,
    maxViolations: 3,
    terminated: false,
    terminationMessage: null,
    warningsIssued: 0,
    maxWarnings: 3,
    message: null,
    displaced: false,
    error: null,
    stream: null,
  });

  // ---------------------------------------------------------------------
  // Demo mode: drive the indicators without opening a camera or a socket,
  // so the screens can be captured on a machine with no webcam.
  //
  // `connected` and `visionReady` are derived at the bottom of this hook
  // rather than written into state by an effect — they are constants in demo
  // mode, and an effect that only copies a constant into state is a render
  // nobody needed.
  // ---------------------------------------------------------------------
  useEffect(() => {
    if (!demo) return undefined;

    const timer = setInterval(() => {
      setStatus((s) => ({
        ...s,
        // A plausible flicker, so the "Gaze tracking active" tag is visibly
        // doing something in a screen recording.
        gazeOnScreen: Math.random() > 0.12,
      }));
    }, 2600);

    return () => clearInterval(timer);
  }, [demo]);

  // Stable refs so the effects don't re-run when the caller re-renders.
  const onWarningRef = useRef(onWarning);
  useEffect(() => { onWarningRef.current = onWarning; }, [onWarning]);

  // ---------------------------------------------------------------------
  // Browser behaviour: tab visibility, window focus, fullscreen
  // ---------------------------------------------------------------------
  useEffect(() => {
    if (!enabled || demo) return undefined;

    const onVisibility = () => {
      if (document.hidden) {
        hiddenSinceRef.current = Date.now();
      } else if (hiddenSinceRef.current) {
        countersRef.current.tabHiddenMs += Date.now() - hiddenSinceRef.current;
        hiddenSinceRef.current = null;
        onWarningRef.current?.({
          type: "tab_switch",
          title: "Exam window left",
          body: "Leaving the exam window is recorded and will be visible to the examiner.",
        });
      }
    };

    const onBlur = () => {
      countersRef.current.blurCount += 1;
    };

    const onFullscreenChange = () => {
      if (!document.fullscreenElement) {
        countersRef.current.fullscreenExited = true;
        onWarningRef.current?.({
          type: "fullscreen_exit",
          title: "Fullscreen exited",
          body: "Please return to fullscreen. This event is recorded for the examiner.",
        });
      }
    };

    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("blur", onBlur);
    document.addEventListener("fullscreenchange", onFullscreenChange);

    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("blur", onBlur);
      document.removeEventListener("fullscreenchange", onFullscreenChange);
    };
  }, [enabled, demo]);

  // ---------------------------------------------------------------------
  // Camera + MediaPipe
  // ---------------------------------------------------------------------
  useEffect(() => {
    if (!enabled || demo) return undefined;
    let cancelled = false;

    async function start() {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { width: 320, height: 240, facingMode: "user" },
          audio: false,
        });
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        streamRef.current = stream;
        setStatus((s) => ({ ...s, stream }));
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play().catch(() => {});
        }
      } catch {
        setStatus((s) => ({ ...s, error: "Camera access was refused. A proctored exam needs the camera." }));
        return;
      }

      try {
        const vision = await import(/* webpackIgnore: true */ VISION_BUNDLE);
        const fileset = await vision.FilesetResolver.forVisionTasks(`${VISION_CDN}/wasm`);
        const landmarker = await vision.FaceLandmarker.createFromOptions(fileset, {
          baseOptions: { modelAssetPath: FACE_LANDMARKER_MODEL, delegate: "GPU" },
          runningMode: "VIDEO",
          numFaces: 2,             // two is all that is needed to answer "is
                                   // someone else here" without paying for more
          outputFaceBlendshapes: false,
          outputFacialTransformationMatrixes: false,
        });
        if (cancelled) {
          landmarker.close();
          return;
        }
        landmarkerRef.current = landmarker;
        setStatus((s) => ({ ...s, visionReady: true }));
        loop();
      } catch {
        // Behaviour monitoring continues; the UI says the camera half is down.
        setStatus((s) => ({
          ...s,
          visionReady: false,
          error: "Face monitoring could not start. Browser activity is still being recorded.",
        }));
      }
    }

    function loop() {
      const video = videoRef.current;
      const landmarker = landmarkerRef.current;

      if (!cancelled && video && landmarker && video.readyState >= 2) {
        const now = performance.now();
        // First frame has no predecessor to measure against, so it contributes
        // no elapsed time rather than the whole span since page load.
        const delta =
          lastFrameRef.current === null
            ? 0
            // Clamp: a backgrounded tab stops rAF entirely, and that gap must
            // not be charged to the candidate as time spent out of frame.
            : Math.min(now - lastFrameRef.current, 1000);
        lastFrameRef.current = now;

        try {
          const result = landmarker.detectForVideo(video, now);
          const faces = result.faceLandmarks?.length ?? 0;

          countersRef.current.maxFaces = Math.max(countersRef.current.maxFaces, faces);

          if (faces === 0) {
            countersRef.current.faceAbsentMs += delta;
            consecutiveRef.current.absent += delta;
            consecutiveRef.current.multi = 0;
          } else if (faces > 1) {
            consecutiveRef.current.multi += delta;
            consecutiveRef.current.absent = 0;
          } else {
            consecutiveRef.current.absent = 0;
            consecutiveRef.current.multi = 0;
          }

          // Gaze is meaningful only when exactly one face is present. When a
          // second face appears, the higher-severity multiple-faces warning
          // takes precedence and is the event the student should act on.
          const gazeOffScreen = faces === 1 && gazeIsOffScreen(result.faceLandmarks[0]);
          if (gazeOffScreen) {
            countersRef.current.gazeOffMs += delta;
            consecutiveRef.current.gaze += delta;
          } else {
            consecutiveRef.current.gaze = 0;
          }

          const warnOnce = (type, active, warning) => {
            if (active && !consecutiveRef.current.fired[type]) {
              consecutiveRef.current.fired[type] = true;
              onWarningRef.current?.({ type, ...warning });
            } else if (!active) {
              consecutiveRef.current.fired[type] = false;
            }
          };

          warnOnce("multiple_faces", consecutiveRef.current.multi >= 2000, {
            title: "Multiple faces detected",
            body: `${faces} faces are visible. Only the student should remain in frame. This flag is recorded for the examiner.`,
          });
          warnOnce("face_absent", consecutiveRef.current.absent >= 3000, {
            title: "Face not detected",
            body: "Please return to the camera frame. This flag is recorded for the examiner.",
          });
          warnOnce("gaze_away", consecutiveRef.current.gaze >= 3000, {
            title: "Gaze away detected",
            body: "Please look back at the exam screen. Sustained gaze-away activity is recorded for the examiner.",
          });

          setStatus((s) => {
            const facePresent = faces > 0;
            const gazeOnScreen = faces > 0 ? !gazeOffScreen : s.gazeOnScreen;
            if (s.facePresent === facePresent && s.faceCount === faces && s.gazeOnScreen === gazeOnScreen) {
              return s; // avoid a re-render when nothing the UI shows changed
            }
            return { ...s, facePresent, faceCount: faces, gazeOnScreen };
          });
        } catch {
          // A dropped frame is not worth reporting; the next one will do.
        }
      }

      if (!cancelled) rafRef.current = requestAnimationFrame(loop);
    }

    start();

    return () => {
      cancelled = true;
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      try {
        landmarkerRef.current?.close?.();
      } catch {
        // MediaPipe WASM sometimes throws during close if interrupted early.
      }
      landmarkerRef.current = null;
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    };
  }, [enabled, demo]);

  // ---------------------------------------------------------------------
  // The socket and the ten-second beat
  // ---------------------------------------------------------------------
  useEffect(() => {
    if (!enabled || demo || !examId || !socketToken) return undefined;

    const base = process.env.NEXT_PUBLIC_WS_BASE || window.location.origin.replace(/^http/, "ws");
    const socket = new WebSocket(`${base}/exams/${examId}/proctor/ws`);
    socketRef.current = socket;

    socket.onopen = () => {
      // The exam token is held in an httpOnly cookie the page cannot read, so
      // the server hands it to this component as a short-lived value at mount.
      // It travels in the first frame rather than the query string: query
      // strings end up in proxy and server access logs, headers and frames do
      // not, and the browser WebSocket API cannot set a header.
      socket.send(
        JSON.stringify({
          type: "auth",
          token: socketToken,
          connection_id: ensureConnectionId(),
        })
      );
    };

    socket.onmessage = (event) => {
      const frame = JSON.parse(event.data);

      if (frame.type === "displaced") {
        setStatus((s) => ({ ...s, displaced: true, connected: false, message: frame.message }));
        return;
      }
      if (frame.type === "terminated") {
        // The server has already finalised and marked the paper; there is
        // nothing for the client to submit and nothing left to save.
        setStatus((s) => ({
          ...s,
          connected: false,
          terminated: true,
          terminationMessage: frame.message,
          violations: frame.violations ?? s.violations,
          maxViolations: frame.max_violations ?? s.maxViolations,
        }));
        return;
      }
      if (frame.type === "ready" || frame.type === "status") {
        setStatus((s) => ({
          ...s,
          connected: true,
          suspicionScore: frame.suspicion_score ?? s.suspicionScore,
          violations: frame.violations ?? s.violations,
          maxViolations: frame.max_violations ?? s.maxViolations,
          terminated: frame.terminated ?? s.terminated,
          warningsIssued: frame.warnings_issued ?? s.warningsIssued,
          maxWarnings: frame.max_warnings ?? s.maxWarnings,
          message: frame.message ?? null,
        }));
      }
    };

    socket.onclose = () => setStatus((s) => ({ ...s, connected: false }));
    socket.onerror = () => setStatus((s) => ({ ...s, connected: false }));

    const beat = setInterval(() => {
      if (socket.readyState !== WebSocket.OPEN) return;

      // A tab hidden right now has not closed its interval yet, so charge the
      // time elapsed so far and restart the window.
      if (hiddenSinceRef.current) {
        countersRef.current.tabHiddenMs += Date.now() - hiddenSinceRef.current;
        hiddenSinceRef.current = Date.now();
      }

      const counters = countersRef.current;
      socket.send(
        JSON.stringify({
          type: "beat",
          connection_id: ensureConnectionId(),
          faces_detected: counters.maxFaces,
          gaze_off_screen_ms: Math.round(counters.gazeOffMs),
          face_absent_ms: Math.round(counters.faceAbsentMs),
          tab_hidden_ms: Math.round(counters.tabHiddenMs),
          window_blur_count: counters.blurCount,
          fullscreen_exited: counters.fullscreenExited,
          client_timestamp: new Date().toISOString(),
        })
      );

      // Counters are cumulative-since-last-beat, so a dropped beat costs ten
      // seconds of detail rather than corrupting a running total.
      countersRef.current = {
        faceAbsentMs: 0,
        gazeOffMs: 0,
        tabHiddenMs: 0,
        blurCount: 0,
        fullscreenExited: false,
        maxFaces: 1,
      };
    }, BEAT_INTERVAL_MS);

    return () => {
      clearInterval(beat);
      if (socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: "bye" }));
      }
      socket.close();
      socketRef.current = null;
    };
  }, [enabled, demo, examId, socketToken]);

  const requestFullscreen = useCallback(async () => {
    try {
      await document.documentElement.requestFullscreen();
    } catch {
      // Refused fullscreen is recorded by the fullscreenchange handler.
    }
  }, []);

  // connectionId is deliberately not returned: it is an implementation detail
  // of the socket, nothing renders it, and reading a ref during render is the
  // kind of thing that works until it does not.
  return {
    videoRef,
    status: demo ? { ...status, connected: true, visionReady: true } : status,
    requestFullscreen,
  };
}
