"use client";

import { useEffect, useState } from "react";
import { Download, Smartphone } from "lucide-react";
import { useI18n } from "../lib/i18n";

export default function PwaRegister({ className = "" }) {
  const { t } = useI18n();
  const [installPrompt, setInstallPrompt] = useState(null);
  const [installed, setInstalled] = useState(false);
  const [ios, setIos] = useState(false);
  const [showIosHint, setShowIosHint] = useState(false);

  useEffect(() => {
    const standalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone;
    queueMicrotask(() => {
      setInstalled(Boolean(standalone));
      setIos(/iphone|ipad|ipod/i.test(window.navigator.userAgent));
    });
    const onBeforeInstall = (event) => {
      event.preventDefault();
      setInstallPrompt(event);
    };
    const onInstalled = () => { setInstalled(true); setInstallPrompt(null); };
    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    window.addEventListener("appinstalled", onInstalled);
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  async function install() {
    if (ios || !installPrompt) { setShowIosHint((shown) => !shown); return; }
    await installPrompt.prompt();
    await installPrompt.userChoice;
    setInstallPrompt(null);
  }

  if (installed) return null;
  return (
    <div className={className}>
      <button type="button" onClick={install} className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-[#D6D6E0] bg-white px-3 text-sm font-medium text-[#41426A] hover:bg-[#F7F7FB]">
        {ios ? <Smartphone className="h-4 w-4" /> : <Download className="h-4 w-4" />}
        {ios ? t("Add to Home Screen") : t("Install app")}
      </button>
      {showIosHint && <p className="mt-2 max-w-xs text-xs text-[#616161]">{t(ios ? "Tap Share in Safari, then choose Add to Home Screen." : "Open your browser menu and choose Install app or Add to Home Screen.")}</p>}
    </div>
  );
}
