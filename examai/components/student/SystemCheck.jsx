"use client";

/**
 * The pre-exam check, done for real.
 *
 * This panel used to be three hardcoded ticks. It claimed the camera worked
 * without ever opening it, which is worse than having no check at all: a
 * student with a broken or blocked webcam was told everything was fine and
 * found out in the middle of a proctored exam, when it is too late to fix.
 *
 * Two deliberate choices about the camera:
 *
 * It shows a live preview rather than a tick, because the thing a candidate
 * actually needs to know is not "a camera exists" but "am I in frame, lit,
 * and recognisable" — and the only way to answer that is to see yourself.
 *
 * It does not grab the camera on page load. An exam portal that raises a
 * permission prompt every time you glance at your results trains people to
 * dismiss prompts. If permission has already been granted the preview starts
 * on its own; otherwise there is a button, and the camera is released as soon
 * as you leave the page so the indicator light does not stay on while you
 * read your feedback.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Camera, CameraOff, CheckCircle2, Loader2, MonitorCheck, Wifi } from "lucide-react";

import { COLORS, STATUS } from "../../lib/theme";
import { Button, Panel } from "../ui/primitives";
import { useI18n } from "../../lib/i18n";

/** Result of one check, as a tone plus a word. Colour never carries it alone. */
function toneFor(state, t) {
  if (state === "ready") return { ...STATUS.good, key: "good", label: t("Ready") };
  if (state === "checking") return { ...STATUS.info, key: "info", label: t("Checking") };
  if (state === "idle") return { ...STATUS.neutral, key: "neutral", label: t("Not checked") };
  return { ...STATUS.critical, key: "critical", label: t("Problem") };
}

function CheckRow({ icon: Icon, label, state, detail, action, t }) {
  const tone = toneFor(state, t);
  const latency = detail.match(/^(Slow — )?(\d+)ms to the server$/);
  const translatedDetail = latency
    ? t(latency[1] ? "Slow — {ms}ms to the server" : "{ms}ms to the server", { ms: latency[2] })
    : t(detail);
  return (
    <li
      className="flex items-center gap-2 rounded border px-3 py-2"
      style={{ borderColor: tone.border, backgroundColor: tone.bg }}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" style={{ color: tone.text }} aria-hidden="true" />
      <span className="min-w-0 flex-1">
        <span className="block text-[11px] font-medium" style={{ color: tone.text }}>
          {label}
        </span>
        {detail && (
          <span className="block text-[10px]" style={{ color: tone.text, opacity: 0.85 }}>
          {translatedDetail}
          </span>
        )}
      </span>
      {action}
      {state === "checking" ? (
        <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" style={{ color: tone.text }} aria-hidden="true" />
      ) : state === "ready" ? (
        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" style={{ color: tone.text }} aria-hidden="true" />
      ) : state === "idle" ? null : (
        <AlertTriangle className="h-3.5 w-3.5 shrink-0" style={{ color: tone.text }} aria-hidden="true" />
      )}
    </li>
  );
}

export default function SystemCheck({ demo = false }) {
  const { t } = useI18n();
  const videoRef = useRef(null);
  const streamRef = useRef(null);

  const [camera, setCamera] = useState(demo ? "ready" : "idle");
  const [cameraDetail, setCameraDetail] = useState(
    demo ? "Preview running" : "Turn the camera on to see yourself"
  );
  const [connection, setConnection] = useState(demo ? "ready" : "checking");
  const [connectionDetail, setConnectionDetail] = useState(demo ? "Connected" : "Measuring…");

  // document.fullscreenEnabled is a plain capability read, not a request, so
  // it needs no permission and no user gesture.
  const [fullscreen, setFullscreen] = useState("checking");

  const stopCamera = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
  }, []);

  const startCamera = useCallback(async () => {
    if (demo) return;
    setCamera("checking");
    setCameraDetail("Waiting for permission…");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 320, height: 240, facingMode: "user" },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
      const track = stream.getVideoTracks()[0];
      const settings = track?.getSettings?.() || {};
      setCamera("ready");
      setCameraDetail(
        track?.label
          ? `${track.label}${settings.width ? ` · ${settings.width}×${settings.height}` : ""}`
          : "Camera working"
      );
    } catch (error) {
      stopCamera();
      setCamera("problem");
      // The three failures a candidate can actually act on are told apart,
      // because "camera failed" leaves them with nothing to do.
      if (error?.name === "NotAllowedError") {
        setCameraDetail("Permission refused — allow camera access in your browser's site settings");
      } else if (error?.name === "NotFoundError" || error?.name === "OverconstrainedError") {
        setCameraDetail("No camera found — connect one before starting a proctored exam");
      } else if (error?.name === "NotReadableError") {
        setCameraDetail("The camera is in use by another app — close it and try again");
      } else {
        setCameraDetail("The camera could not be started");
      }
    }
  }, [demo, stopCamera]);

  // Start on our own only if permission is already granted, so opening this
  // page never raises a prompt the student did not ask for.
  useEffect(() => {
    if (demo) return undefined;
    let cancelled = false;

    navigator.permissions
      ?.query({ name: "camera" })
      .then((result) => {
        if (!cancelled && result.state === "granted") startCamera();
      })
      .catch(() => {
        // Firefox and Safari do not expose the camera permission here. The
        // button is the fallback, which is why it is always shown.
      });

    return () => {
      cancelled = true;
    };
  }, [demo, startCamera]);

  // Release the camera on the way out. Without this the indicator light stays
  // on while the student reads their results, which is alarming and rude.
  useEffect(() => stopCamera, [stopCamera]);

  useEffect(() => {
    let cancelled = false;
    // Deferred past the effect body: reading it during render would differ
    // between the server and the client and break hydration, and setting it
    // synchronously here cascades an extra render on every mount.
    queueMicrotask(() => {
      if (cancelled) return;
      setFullscreen(document.fullscreenEnabled ? "ready" : "problem");
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // A real round trip to the API, not navigator.onLine — which only reports
  // whether an interface is up, and is cheerfully true on a wifi network with
  // no route to anything.
  useEffect(() => {
    if (demo) return undefined;
    let cancelled = false;
    const started = performance.now();

    fetch("/api/auth/me", { cache: "no-store" })
      .then((res) => {
        if (cancelled) return;
        const ms = Math.round(performance.now() - started);
        if (!res.ok) {
          setConnection("problem");
          setConnectionDetail("Signed out — reload the page");
          return;
        }
        setConnection("ready");
        setConnectionDetail(ms > 800 ? `Slow — ${ms}ms to the server` : `${ms}ms to the server`);
      })
      .catch(() => {
        if (cancelled) return;
        setConnection("problem");
        setConnectionDetail("Cannot reach the server");
      });

    return () => {
      cancelled = true;
    };
  }, [demo, t]);

  const allReady = camera === "ready" && fullscreen === "ready" && connection === "ready";

  return (
    <Panel
      title={t("Before you start")}
      subtitle={
        allReady
          ? t("Everything checks out — you are ready to sit a proctored exam")
          : t("Check these before starting a proctored exam")
      }
    >
      <div className="grid gap-3 sm:grid-cols-[minmax(0,200px)_minmax(0,1fr)]">
        {/* ---- the preview ---- */}
        <div>
          <div
            className="relative h-40 overflow-hidden rounded border sm:aspect-[4/3] sm:h-auto"
            style={{ borderColor: COLORS.border, backgroundColor: "#1A1A1A" }}
          >
            {demo ? (
              <div className="flex h-full w-full items-center justify-center">
                <div className="text-center">
                  <Camera className="mx-auto h-6 w-6 text-white/40" aria-hidden="true" />
                  <p className="mt-1 text-[10px] text-white/50">{t("Camera preview")}</p>
                </div>
              </div>
            ) : (
              <>
                <video
                  ref={videoRef}
                  muted
                  playsInline
                  // Mirrored, because an unmirrored preview of yourself is
                  // disorienting when you try to move into frame.
                  className="h-full w-full scale-x-[-1] object-cover"
                  aria-label="Your camera preview"
                />
                {camera !== "ready" && (
                  <div className="absolute inset-0 flex items-center justify-center">
                    <div className="px-3 text-center">
                      {camera === "checking" ? (
                        <Loader2 className="mx-auto h-6 w-6 animate-spin text-white/60" aria-hidden="true" />
                      ) : (
                        <CameraOff className="mx-auto h-6 w-6 text-white/40" aria-hidden="true" />
                      )}
                      <p className="mt-1.5 text-[10px] text-white/60">
                        {camera === "checking" ? t("Starting…") : t("Camera off")}
                      </p>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>

          {!demo && (
            <Button
              variant={camera === "ready" ? "secondary" : "primary"}
              className="mt-2 w-full"
              onClick={camera === "ready" ? stopCamera : startCamera}
              disabled={camera === "checking"}
            >
              {camera === "ready" ? (
                <>
                  <CameraOff className="h-3.5 w-3.5" /> {t("Turn camera off")}
                </>
              ) : (
                <>
                  <Camera className="h-3.5 w-3.5" /> {t("Turn camera on")}
                </>
              )}
            </Button>
          )}
        </div>

        {/* ---- the checks ---- */}
        <div>
          <ul className="space-y-2">
            <CheckRow icon={Camera} label={t("Camera")} state={camera} detail={cameraDetail} t={t} />
            <CheckRow
              icon={MonitorCheck}
              label={t("Fullscreen")}
              state={fullscreen}
              t={t}
              detail={
                fullscreen === "ready"
                  ? t("This browser can enter fullscreen")
                  : t("This browser blocks fullscreen — a proctored exam needs it")
              }
            />
            <CheckRow icon={Wifi} label={t("Connection")} state={connection} detail={connectionDetail} t={t} />
          </ul>

          <div
            className="mt-3 flex items-start gap-2 rounded border px-3 py-2 text-[11px]"
            style={{ borderColor: COLORS.accentBorder, backgroundColor: COLORS.accentSoft, color: COLORS.accentDark }}
          >
            <Camera className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              {t("During a proctored exam your camera is analysed on this device to check you are present and alone. No video is uploaded — only the resulting flags. Leaving the exam window or another face appearing counts as a violation, and three violations submit your paper automatically.")}
            </span>
          </div>
        </div>
      </div>
    </Panel>
  );
}
