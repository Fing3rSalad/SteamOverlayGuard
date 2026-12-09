const manifest = {"name":"SteamOverlayGuard"};
const API_VERSION = 2;
const internalAPIConnection = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!internalAPIConnection) {
    throw new Error('[@decky/api]: Failed to connect to the loader as as the loader API was not initialized. This is likely a bug in Decky Loader.');
}
let api;
try {
    api = internalAPIConnection.connect(API_VERSION, manifest.name);
}
catch {
    api = internalAPIConnection.connect(1, manifest.name);
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version 1. Some features may not work.`);
}
if (api._version != API_VERSION) {
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version ${api._version}. Some features may not work.`);
}
const callable = api.callable;
const definePlugin = (fn) => {
    return (...args) => {
        return fn(...args);
    };
};

const getStatus = callable("get_status");
const setEnabled = callable("set_enabled");
const setAutostart = callable("set_autostart");
const labels = {
    off: "Service arrêté",
    waiting: "En attente d’un menu Steam en jeu",
    guarding: "Relais manette actif dans le menu Steam",
    error: "Service indisponible",
};
function Settings() {
    const [status, setStatus] = SP_REACT.useState();
    const [busy, setBusy] = SP_REACT.useState(false);
    const [error, setError] = SP_REACT.useState("");
    const updating = SP_REACT.useRef(false);
    const revision = SP_REACT.useRef(0);
    const operationError = SP_REACT.useRef("");
    SP_REACT.useEffect(() => {
        let active = true;
        async function refresh() {
            if (updating.current)
                return;
            const request = ++revision.current;
            try {
                const next = await getStatus();
                if (active && request === revision.current) {
                    setStatus(next);
                    setError(operationError.current);
                }
            }
            catch {
                if (active && request === revision.current)
                    setError("Connexion au service Decky indisponible.");
            }
        }
        void refresh();
        const timer = window.setInterval(refresh, 1500);
        return () => {
            active = false;
            window.clearInterval(timer);
        };
    }, []);
    async function toggle(update, enabled, failure) {
        if (updating.current)
            return;
        updating.current = true;
        revision.current++;
        setBusy(true);
        operationError.current = "";
        setError("");
        try {
            setStatus(await update(enabled));
        }
        catch {
            operationError.current = failure;
            setError(failure);
        }
        finally {
            updating.current = false;
            setBusy(false);
        }
    }
    return (SP_JSX.jsxs(DFL.PanelSection, { children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "Activer le relais", checked: status?.enabled ?? false, disabled: !status || busy, onChange: (on) => void toggle(setEnabled, on, "Impossible de changer l’état du service.") }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ToggleField, { label: "Lancer au d\u00E9marrage", description: status && !status.autostart_available ? "Réglage de démarrage indisponible." : "Active le relais au prochain chargement de Decky.", checked: status?.autostart ?? false, disabled: !status?.autostart_available || busy, onChange: (on) => void toggle(setAutostart, on, "Impossible d’enregistrer le réglage de démarrage.") }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Field, { label: error || (status ? labels[status.state] : "Connexion au service…"), description: status?.detail }) })] }));
}
var index = definePlugin(() => ({
    name: "SteamOverlayGuard",
    titleView: SP_JSX.jsx("div", { children: "SteamOverlayGuard" }),
    content: SP_JSX.jsx(Settings, {}),
    icon: SP_JSX.jsx("span", { "aria-hidden": "true", children: "\u25C8" }),
}));

export { index as default };
//# sourceMappingURL=index.js.map
