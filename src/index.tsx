import { addEventListener, callable, definePlugin, removeEventListener } from "@decky/api";
import { ButtonItem, Field, PanelSection, PanelSectionRow, staticClasses } from "@decky/ui";
import { useEffect, useState } from "react";

type Status = { state: "starting" | "idle" | "active" | "bypass" | "error" | "offline"; target?: string };
const status = callable<[], Status>("get_status");
const restart = callable<[], void>("restart");
const steamReady = callable<[], void>("steam_ready");
const labels = {
  fr: ["Démarrage…", "En attente d’un menu en jeu", "Protection active", "Protection ignorée", "Protection suspendue", "Relais arrêté", "Relancer le relais", "Activation automatique pour DualSense Edge et Xbox Elite, quel que soit le réglage Steam Input."],
  en: ["Starting…", "Waiting for an in-game menu", "Protection active", "Bypassed", "Protection paused", "Relay offline", "Restart relay", "Automatic for DualSense Edge and Xbox Elite regardless of Steam Input settings."],
  de: ["Start…", "Warten auf das Spielmenü", "Schutz aktiv", "Schutz übersprungen", "Schutz pausiert", "Weiterleitung beendet", "Neu starten", "Automatisch für DualSense Edge und Xbox Elite unabhängig von Steam Input."],
  es: ["Iniciando…", "Esperando el menú en el juego", "Protección activa", "Sin protección", "Protección en pausa", "Servicio detenido", "Reiniciar", "Automático para DualSense Edge y Xbox Elite con o sin Steam Input."],
};
function Panel() {
  const t = labels[navigator.language.split("-")[0] as keyof typeof labels] ?? labels.en;
  const [info, setInfo] = useState<Status>({ state: "starting" });
  useEffect(() => {
    let initial = true;
    const listener = addEventListener<[Status]>("guard_status", value => {
      initial = false;
      setInfo(value);
    });
    void status().then(value => { if (initial) setInfo(value); })
      .catch(() => { if (initial) setInfo({ state: "offline" }); });
    return () => { initial = false; removeEventListener("guard_status", listener); };
  }, []);
  const pad = info.target === "ds5-edge" ? "DualSense Edge" : info.target === "xbox-elite" ? "Xbox Elite" : info.target;
  return <PanelSection>
    <PanelSectionRow><Field label={t[["starting","idle","active","bypass","error","offline"].indexOf(info.state)]}
      description={t[7]}>{pad}</Field></PanelSectionRow>
    {["starting","error","offline"].includes(info.state) && <PanelSectionRow>
      <ButtonItem layout="below" onClick={() => void restart()}>{t[6]}</ButtonItem>
    </PanelSectionRow>}
    <PanelSectionRow><small>v0.2.5</small></PanelSectionRow>
  </PanelSection>;
}
export default definePlugin(() => {
  // Decky loads this module in Steam even when the QAM stays closed.
  void steamReady().catch(error => console.error("Steam Overlay Guard startup", error));
  return {
    name: "Steam Overlay Guard",
    titleView: <div className={staticClasses.Title}>Steam Overlay Guard</div>,
    content: <Panel />,
    icon: <span aria-hidden="true">⛨</span>,
    onDismount: () => {},
  };
});
