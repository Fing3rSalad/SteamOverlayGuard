import { callable, definePlugin } from "@decky/api";
import { Field, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useRef, useState } from "react";

type ServiceStatus = {
  enabled: boolean;
  autostart: boolean;
  autostart_available: boolean;
  state: "off" | "waiting" | "guarding" | "error";
  detail?: string;
};

const getStatus = callable<[], ServiceStatus>("get_status");
const setEnabled = callable<[boolean], ServiceStatus>("set_enabled");
const setAutostart = callable<[boolean], ServiceStatus>("set_autostart");
const labels = {
  off: "Service arrêté",
  waiting: "En attente d’un menu Steam en jeu",
  guarding: "Relais manette actif dans le menu Steam",
  error: "Service indisponible",
};

function Settings() {
  const [status, setStatus] = useState<ServiceStatus>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const updating = useRef(false);
  const revision = useRef(0);
  const operationError = useRef("");

  useEffect(() => {
    let active = true;
    async function refresh() {
      if (updating.current) return;
      const request = ++revision.current;
      try {
        const next = await getStatus();
        if (active && request === revision.current) {
          setStatus(next);
          setError(operationError.current);
        }
      } catch {
        if (active && request === revision.current) setError("Connexion au service Decky indisponible.");
      }
    }
    void refresh();
    const timer = window.setInterval(refresh, 1500);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  async function toggle(update: (value: boolean) => Promise<ServiceStatus>, enabled: boolean, failure: string) {
    if (updating.current) return;
    updating.current = true;
    revision.current++;
    setBusy(true);
    operationError.current = "";
    setError("");
    try {
      setStatus(await update(enabled));
    } catch {
      operationError.current = failure;
      setError(failure);
    } finally {
      updating.current = false;
      setBusy(false);
    }
  }

  return (
    <PanelSection>
      <PanelSectionRow>
        <ToggleField
          label="Activer le relais"
          checked={status?.enabled ?? false}
          disabled={!status || busy}
          onChange={(on) => void toggle(setEnabled, on, "Impossible de changer l’état du service.")}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField
          label="Lancer au démarrage"
          description={status && !status.autostart_available ? "Réglage de démarrage indisponible." : "Active le relais au prochain chargement de Decky."}
          checked={status?.autostart ?? false}
          disabled={!status?.autostart_available || busy}
          onChange={(on) => void toggle(setAutostart, on, "Impossible d’enregistrer le réglage de démarrage.")}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <Field label={error || (status ? labels[status.state] : "Connexion au service…")} description={status?.detail} />
      </PanelSectionRow>
    </PanelSection>
  );
}

export default definePlugin(() => ({
  name: "SteamOverlayGuard",
  titleView: <div>SteamOverlayGuard</div>,
  content: <Settings />,
  icon: <span aria-hidden="true">◈</span>,
}));
