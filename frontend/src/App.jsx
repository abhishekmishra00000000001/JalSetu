import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, ArrowDownRight, ArrowUpRight, CalendarDays, Check, ChevronDown, CircleHelp, Droplets, FileDown, Gauge, LayoutDashboard, LogIn, LogOut, MapPin, Menu, MessageSquareText, Moon, Search, Send, ShieldCheck, Smartphone, Sun, Waves, Zap } from "lucide-react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import "./App.css";
import "./theme.css";

const navigation = [["Overview", LayoutDashboard], ["Schemes", MapPin], ["Schedules", CalendarDays], ["Alerts", ShieldCheck], ["Copilot", MessageSquareText], ["Operator demo", Smartphone]];
const API = "/api";

function readCookie(name) {
  return document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith(`${name}=`))?.slice(name.length + 1) ?? "";
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers ?? {});
  if (options.body && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const method = (options.method ?? "GET").toUpperCase();
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    if (!readCookie("csrftoken")) await fetch(`${API}/auth/csrf/`, { credentials: "include" });
    headers.set("X-CSRFToken", decodeURIComponent(readCookie("csrftoken")));
  }
  const response = await fetch(`${API}${path}`, { ...options, method, headers, credentials: "include" });
  const data = response.status === 204 ? null : await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data?.detail ?? Object.values(data ?? {}).flat().join(" ") ?? `Request failed (${response.status})`;
    const error = new Error(detail);
    error.status = response.status;
    throw error;
  }
  return data;
}

function formatNumber(value, digits = 0) {
  if (value === null || value === undefined || value === "") return "—";
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: digits }).format(Number(value));
}

function localDateKey() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date());
}

function shiftDate(dateKey, days) {
  const value = new Date(`${dateKey}T00:00:00Z`);
  value.setUTCDate(value.getUTCDate() + days);
  return value.toISOString().slice(0, 10);
}

function Metric({ icon: Icon, label, value, change, tone, down }) {
  return <article className="metric card"><div className="metric-label"><span className={`metric-icon ${tone}`}><Icon size={17}/></span>{label}<CircleHelp className="help-icon" size={14}/></div><strong className="metric-value">{value}</strong><div className="metric-change"><span className={down ? "change-warn" : ""}>{down ? <ArrowDownRight size={14}/> : <ArrowUpRight size={14}/ >}{change}</span><small>{label === "Active schemes" ? "in selected district" : "latest available data"}</small></div></article>;
}

function SchemeMap({ rows }) {
  return <div className="map-wrap"><MapContainer center={[20.25, 83.7]} zoom={7} scrollWheelZoom={false} zoomControl={false}><TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/>{rows.filter((s) => s.latitude && s.longitude).map((s) => { const state = s.state ?? "unknown"; const color = state === "critical" ? "#ce6955" : state === "watch" ? "#d29b37" : "#438b71"; return <CircleMarker key={s.id} center={[Number(s.latitude), Number(s.longitude)]} radius={8} pathOptions={{ color, fillColor: color, fillOpacity: .9, weight: 2 }}><Popup><b>{s.name}</b><br/>{s.district_name} · {s.efficiency === null ? "No audit yet" : `${s.efficiency}% efficiency`}</Popup></CircleMarker>; })}</MapContainer><div className="map-legend"><span><i className="healthy"/>Healthy</span><span><i className="watch"/>Monitor</span><span><i className="critical"/>Action needed</span></div><span className="map-caption">Live scheme locations</span></div>;
}

function Status({ state }) {
  if (!state) return <span className="status unknown"><i/>Not audited</span>;
  return <span className={`status ${state}`}><i/>{state === "healthy" ? "Healthy" : state === "watch" ? "Monitor" : "Action needed"}</span>;
}

function AlertItem({ alert, onResolve, busy }) {
  const kind = alert.severity === "critical" ? "critical" : alert.severity === "warning" ? "warning" : "info";
  const Icon = kind === "critical" ? AlertTriangle : kind === "warning" ? Activity : Zap;
  const timestamp = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" }).format(new Date(alert.created_at));
  return <div className="alert-row"><span className={`alert-icon ${kind}`}><Icon size={15}/></span><div className="alert-copy"><strong>{alert.type.replaceAll("_", " ")} · {alert.scheme_name ?? "General"}</strong><small>{alert.message}{alert.pump_name ? ` · ${alert.pump_name}` : ""}</small><small className="alert-action">Suggested: {alert.suggested_action}</small></div><time>{timestamp}</time>{!alert.resolved && onResolve && <button className="small-button" disabled={busy} onClick={() => onResolve(alert.id)}>Resolve</button>}</div>;
}

function LoginDialog({ onClose, onLogin, busy, error }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  return <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}><section className="login-dialog card" role="dialog" aria-modal="true" aria-labelledby="login-title"><button className="modal-close" onClick={onClose} aria-label="Close sign in">×</button><span className="login-mark"><Droplets size={20}/></span><h2 id="login-title">Sign in to operations</h2><p>Use your JalSetu official or admin account to view audit data and manage schedules and alerts.</p><form onSubmit={(event) => { event.preventDefault(); onLogin(username, password); }}><label>Username<input autoFocus autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} required/></label><label>Password<input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required/></label>{error && <div className="inline-error">{error}</div>}<button className="primary-button login-submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button></form></section></div>;
}

function App() {
  const [district, setDistrict] = useState("all");
  const [active, setActive] = useState("Overview");
  const [menuOpen, setMenuOpen] = useState(false);
  const [toast, setToast] = useState("");
  const [districts, setDistricts] = useState([]);
  const [schemes, setSchemes] = useState([]);
  const [summary, setSummary] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showLogin, setShowLogin] = useState(false);
  const [loginBusy, setLoginBusy] = useState(false);
  const [loginError, setLoginError] = useState("");
  const [alertFilter, setAlertFilter] = useState("open");
  const [busyAlert, setBusyAlert] = useState(null);
  const [selectedScheme, setSelectedScheme] = useState("");
  const [startDate, setStartDate] = useState(localDateKey);
  const [scheduleDays, setScheduleDays] = useState(7);
  const [schedules, setSchedules] = useState([]);
  const [scheduleResult, setScheduleResult] = useState(null);
  const [scheduleBusy, setScheduleBusy] = useState(false);
  const [waterBalance, setWaterBalance] = useState(null);
  const [balanceBusy, setBalanceBusy] = useState(false);
  const [schemeSearch, setSchemeSearch] = useState("");
  const [detailSchemeId, setDetailSchemeId] = useState("");
  const [schemeDetail, setSchemeDetail] = useState(null);
  const [schemeDetailBusy, setSchemeDetailBusy] = useState(false);
  const [schemeDetailError, setSchemeDetailError] = useState("");
  const [messages, setMessages] = useState([]);
  const [pumpCode, setPumpCode] = useState("P1");
  const [runHours, setRunHours] = useState("6.5");
  const [energyKwh, setEnergyKwh] = useState("42");
  const [canalLevel, setCanalLevel] = useState("3.2");
  const [messageChannel, setMessageChannel] = useState("sms");
  const [simulatorBusy, setSimulatorBusy] = useState(false);
  const [simulatorResult, setSimulatorResult] = useState(null);
  const [chatSessionId, setChatSessionId] = useState(() => globalThis.crypto?.randomUUID?.() ?? `copilot-${Date.now()}`);
  const [copilotLanguage, setCopilotLanguage] = useState("auto");
  const [theme, setTheme] = useState(() => {
    try {
      return window.localStorage.getItem("jalsetu-theme") === "dark" ? "dark" : "light";
    } catch {
      return "light";
    }
  });
  const [chatInput, setChatInput] = useState("");
  const [chatMessages, setChatMessages] = useState([]);
  const [chatBusy, setChatBusy] = useState(false);
  const [reportBusy, setReportBusy] = useState(false);
  const [reportResult, setReportResult] = useState(null);
  const canManage = Boolean(user && (user.is_staff || user.roles?.some((role) => ["official", "admin"].includes(role))));

  const performance = useMemo(() => new Map((summary?.scheme_performance ?? []).map((item) => [item.scheme_id, item])), [summary]);
  const rows = useMemo(() => schemes.filter((scheme) => district === "all" || String(scheme.district) === district).map((scheme) => {
    const info = performance.get(scheme.id);
    const efficiency = info ? Number(info.efficiency_pct) : null;
    return { ...scheme, efficiency, loss: info ? Number(info.loss_estimate_m3) : null, state: efficiency === null ? null : efficiency < 45 ? "critical" : efficiency < 70 ? "watch" : "healthy" };
  }), [schemes, district, performance]);
  const currentSchemeId = rows.some((scheme) => String(scheme.id) === selectedScheme)
    ? selectedScheme
    : String(rows[0]?.id ?? "");
  const visibleAlerts = useMemo(() => alerts.filter((item) => {
    const districtMatches = district === "all" || String(schemes.find((scheme) => scheme.id === item.scheme)?.district) === district;
    return districtMatches && (alertFilter === "all" || (alertFilter === "open" ? !item.resolved : item.resolved));
  }), [alerts, alertFilter, district, schemes]);
  const [today] = useState(() => new Date());
  const date = new Intl.DateTimeFormat("en-IN", { weekday: "long", day: "numeric", month: "long", timeZone: "Asia/Kolkata" }).format(today);

  const loadProtected = useCallback(async () => {
    const [nextSummary, nextAlerts] = await Promise.all([
      api("/dashboard/summary/"),
      api("/alerts/"),
    ]);
    setSummary(nextSummary);
    setAlerts(nextAlerts);
  }, []);

  const loadBase = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [districtList, schemeList, session] = await Promise.all([
        api("/districts/"), api("/schemes/"), api("/auth/session/"),
      ]);
      setDistricts(districtList);
      setSchemes(schemeList);
      setUser(session.is_authenticated ? session : null);
      if (session.is_authenticated) await loadProtected();
      else { setSummary(null); setAlerts([]); }
    } catch (requestError) {
      setError(requestError.message || "Could not load the dashboard. Start the Django server and try again.");
    } finally {
      setLoading(false);
    }
  }, [loadProtected]);

  useEffect(() => { loadBase(); }, [loadBase]);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem("jalsetu-theme", theme);
    } catch {
      // Keep the selected theme for this session when browser storage is unavailable.
    }
  }, [theme]);
  useEffect(() => { if (!toast) return undefined; const timer = window.setTimeout(() => setToast(""), 3500); return () => window.clearTimeout(timer); }, [toast]);
  useEffect(() => { if (!selectedScheme && schemes.length) setSelectedScheme(String(schemes[0].id)); }, [selectedScheme, schemes]);

  const schemeQuery = useMemo(() => {
    const start = new Date(`${startDate}T00:00:00`);
    start.setDate(start.getDate() + Number(scheduleDays) - 1);
    return `from=${encodeURIComponent(startDate)}&to=${encodeURIComponent(start.toISOString().slice(0, 10))}`;
  }, [startDate, scheduleDays]);

  const loadSchedules = useCallback(async () => {
    if (!currentSchemeId) return;
    try {
      const items = await api(`/schemes/${currentSchemeId}/schedule/?${schemeQuery}`);
      setSchedules(items);
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    }
  }, [currentSchemeId, schemeQuery]);

  const loadMessages = useCallback(async () => {
    try { setMessages(await api("/messaging/outbox/")); }
    catch (requestError) { setToast(requestError.message); }
  }, []);

  const loadSchemeDetail = useCallback(async () => {
    if (!detailSchemeId || !canManage) return;
    setSchemeDetailBusy(true);
    setSchemeDetailError("");
    const today = localDateKey();
    try {
      const [scheme, balance, savedSchedules, pumpLogs, openAlerts] = await Promise.all([
        api(`/schemes/${detailSchemeId}/`),
        api(`/schemes/${detailSchemeId}/water-balance/?period=month`),
        api(`/schemes/${detailSchemeId}/schedule/?from=${today}&to=${shiftDate(today, 6)}`),
        api(`/pump-logs/?scheme_id=${detailSchemeId}&from=${shiftDate(today, -13)}&to=${today}`),
        api("/alerts/?resolved=false"),
      ]);
      const recentLogs = pumpLogs.filter((item) => (
        Number(item.scheme_id) === Number(detailSchemeId) && item.date >= shiftDate(today, -13)
      ));
      const relatedAlerts = openAlerts.filter((item) => Number(item.scheme) === Number(detailSchemeId));
      setSchemeDetail({ scheme, balance, schedules: savedSchedules, logs: recentLogs, alerts: relatedAlerts });
    } catch (requestError) {
      setSchemeDetail(null);
      setSchemeDetailError(requestError.message || "Could not load this scheme's detail.");
    } finally {
      setSchemeDetailBusy(false);
    }
  }, [canManage, detailSchemeId]);

  const openSchemeDetail = (schemeId) => {
    setDetailSchemeId(String(schemeId));
    setSelectedScheme(String(schemeId));
    setSchemeDetail(null);
    setSchemeDetailError("");
    setActive("Scheme detail");
  };

  useEffect(() => { if (active === "Schedules") loadSchedules(); }, [active, loadSchedules]);
  useEffect(() => { if (active === "Operator demo" && canManage) loadMessages(); }, [active, canManage, loadMessages]);
  useEffect(() => { if (active === "Scheme detail") loadSchemeDetail(); }, [active, loadSchemeDetail]);

  const submitSimulatedLog = async (event) => {
    event.preventDefault();
    if (!currentSchemeId) return;
    setSimulatorBusy(true);
    setSimulatorResult(null);
    try {
      const body = `LOG ${pumpCode.trim()} ${runHours} ${energyKwh}${canalLevel === "" ? "" : ` ${canalLevel}`}`;
      const result = await api("/messaging/simulate/", {
        method: "POST",
        body: JSON.stringify({ scheme_id: currentSchemeId, body, channel: messageChannel }),
      });
      setSimulatorResult(result);
      await loadMessages();
      setToast("Simulated operator reading recorded");
    } catch (requestError) { setToast(requestError.message); }
    finally { setSimulatorBusy(false); }
  };

  const submitCopilotQuestion = async (event, question) => {
    event?.preventDefault();
    const message = (question ?? chatInput).trim();
    if (!message || chatBusy) return;
    const history = chatMessages.slice(-12).map(({ role, content }) => ({ role, content }));
    setChatMessages((items) => [...items, { role: "user", content: message }]);
    setChatInput("");
    setChatBusy(true);
    try {
      const result = await api("/copilot/chat/", {
        method: "POST",
        body: JSON.stringify({ message, session_id: chatSessionId, history, language: copilotLanguage }),
      });
      setChatSessionId(result.session_id);
      setChatMessages((items) => [...items, { role: "assistant", content: result.answer, chart: result.chart, sources: result.sources ?? [], mode: result.mode }]);
    } catch (requestError) {
      setChatMessages((items) => [...items, { role: "assistant", content: requestError.message || "The Copilot request failed." }]);
    } finally { setChatBusy(false); }
  };

  const requestCopilotReport = async (params) => {
    setReportBusy(true);
    setReportResult(null);
    try { setReportResult(await api("/copilot/report/", { method: "POST", body: JSON.stringify(params) })); }
    catch (requestError) { setToast(requestError.message); }
    finally { setReportBusy(false); }
  };

  const loadBalance = async (schemeId) => {
    setBalanceBusy(true);
    setWaterBalance(null);
    try { setWaterBalance(await api(`/schemes/${schemeId}/water-balance/?period=month`)); }
    catch (requestError) { setToast(requestError.status === 403 ? "Sign in as an official to view water balances." : requestError.message); }
    finally { setBalanceBusy(false); }
  };

  const signIn = async (username, password) => {
    setLoginBusy(true); setLoginError("");
    try {
      const session = await api("/auth/session/", { method: "POST", body: JSON.stringify({ username, password }) });
      setUser(session); setShowLogin(false); await loadProtected();
      setToast(`Signed in as ${session.username}`);
    } catch (requestError) { setLoginError(requestError.message); }
    finally { setLoginBusy(false); }
  };

  const signOut = async () => {
    try { await api("/auth/session/", { method: "POST", body: JSON.stringify({ action: "logout" }) }); }
    finally { setUser(null); setSummary(null); setAlerts([]); setToast("Signed out"); }
  };

  const resolveAlert = async (id) => {
    setBusyAlert(id);
    try {
      await api(`/alerts/${id}/resolve/`, { method: "POST", body: "{}" });
      setAlerts((items) => items.map((item) => item.id === id ? { ...item, resolved: true } : item));
      setToast("Alert marked resolved");
    } catch (requestError) { setToast(requestError.message); }
    finally { setBusyAlert(null); }
  };

  const generateSchedule = async () => {
    if (!currentSchemeId) return;
    setScheduleBusy(true); setScheduleResult(null);
    try {
      const result = await api(`/schemes/${currentSchemeId}/schedule/generate/`, { method: "POST", body: JSON.stringify({ start_date: startDate, days: Number(scheduleDays) }) });
      setScheduleResult(result); setSchedules(result.schedules); setToast("Schedule generated and saved");
    } catch (requestError) { setToast(requestError.message); }
    finally { setScheduleBusy(false); }
  };

  const exportNotice = () => {
    if (!rows.length) { setToast("There is no scheme data to export."); return; }
    const fields = ["name", "district_name", "pump_count", "efficiency", "loss"];
    const csv = [fields.join(","), ...rows.map((item) => fields.map((key) => `"${String(item[key] ?? "").replaceAll('"', '""')}"`).join(","))].join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a"); link.href = url; link.download = "jalsetu-schemes.csv"; link.click(); URL.revokeObjectURL(url);
  };

  const title = { Schemes: "Scheme directory", "Scheme detail": "Scheme detail", Schedules: "Pump schedules", Alerts: "Alert center", Copilot: "Water audit copilot", "Operator demo": "Operator log simulator" };
  const copy = { Schemes: "Browse live scheme locations, pump counts, and the latest audit efficiency.", "Scheme detail": "Review audit performance, pump operation, saved schedules, and alerts for one scheme.", Schedules: "Review saved pump plans or generate a cost-aware schedule for a scheme.", Alerts: "Review audit findings and mark resolved items after follow-up.", Copilot: "Ask grounded questions about scheme audits, schedules, losses, and operating guidance.", "Operator demo": "Send a sample SMS or WhatsApp reading and see it saved to the message outbox and pump log." };
  const efficiency = summary?.average_efficiency_pct;
  const savings = summary?.estimated_savings_30d;
  const chartData = rows.filter((scheme) => scheme.efficiency !== null).map((scheme) => ({ name: scheme.name.length > 14 ? `${scheme.name.slice(0, 12)}…` : scheme.name, efficiency: scheme.efficiency }));

  return <div className="app-shell" data-theme={theme}>
    <aside className={`sidebar ${menuOpen ? "open" : ""}`}><div className="brand"><span className="brand-mark"><Droplets size={21} fill="currentColor"/></span><span className="brand-name">JAL<span>SETU</span></span><button className="close-menu" onClick={() => setMenuOpen(false)} aria-label="Close menu"><Menu size={18}/></button></div><p className="nav-caption">IRRIGATION OPERATIONS</p><nav aria-label="Main navigation">{navigation.map(([name, Icon]) => <button key={name} className={`nav-link ${active === name ? "selected" : ""}`} onClick={() => { setActive(name); setMenuOpen(false); }}><Icon size={18}/><span>{name}</span>{name === "Alerts" && alerts.filter((item) => !item.resolved).length > 0 && <b>{alerts.filter((item) => !item.resolved).length}</b>}</button>)}</nav><div className="sidebar-bottom"><div className="advisory"><ShieldCheck size={17}/><div><strong>Advisory mode</strong><small>Operators make final decisions.</small></div></div><button className="nav-link settings" onClick={user ? signOut : () => setShowLogin(true)}>{user ? <LogOut size={18}/> : <LogIn size={18}/>}<span>{user ? "Sign out" : "Official sign in"}</span></button><div className="profile"><span className="avatar">{user ? user.username.slice(0, 2).toUpperCase() : "JS"}</span><div><strong>{user?.username ?? "Guest viewer"}</strong><small>{user ? (canManage ? "Official operations" : "Signed in") : "Public scheme directory"}</small></div>{user && <button className="icon-button" onClick={signOut} aria-label="Sign out"><LogOut size={14}/></button>}</div></div></aside>
    <main className="main-area"><header className="topbar"><button className="mobile-menu" onClick={() => setMenuOpen(true)} aria-label="Open menu"><Menu size={20}/></button><div className="breadcrumbs"><span>Operations</span><i>/</i><strong>{active}</strong></div><div className="top-actions"><span className="date"><CalendarDays size={15}/>{date}</span><button className="theme-toggle" onClick={() => setTheme((current) => current === "light" ? "dark" : "light")} aria-label={theme === "light" ? "Switch to dark mode" : "Switch to light mode"} title={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}>{theme === "light" ? <Moon size={16}/> : <Sun size={16}/>}</button><button className="search-button" aria-label="Refresh data" title="Refresh data" onClick={loadBase}><Activity size={17}/></button><button className="top-avatar" onClick={() => user ? signOut() : setShowLogin(true)} title={user ? "Sign out" : "Sign in"}>{user ? user.username.slice(0, 2).toUpperCase() : "JS"}</button></div></header>
      <div className="content"><section className="page-head"><div><span className="eyebrow">ODISHA LIFT IRRIGATION</span><h1>{active === "Overview" ? `Welcome${user ? `, ${user.username}` : " to JalSetu"}` : title[active]}</h1><p>{active === "Overview" ? "Live scheme records and the latest audit results from your district." : copy[active]}</p></div><div className="head-actions"><label className="district-filter"><MapPin size={15}/><select value={district} onChange={(event) => setDistrict(event.target.value)} aria-label="Filter by district"><option value="all">All districts</option>{districts.map((item) => <option key={item.id} value={String(item.id)}>{item.name}</option>)}</select><ChevronDown size={13}/></label><button className="primary-button" onClick={exportNotice}><FileDown size={15}/>Export CSV</button></div></section>
        {error && <div className="error-banner"><AlertTriangle size={16}/><span>{error}</span><button onClick={loadBase}>Retry</button></div>}
        {loading ? <section className="placeholder card"><span><Waves size={24}/></span><h2>Loading JalSetu data</h2><p>Connecting to the Django API…</p></section> : active === "Overview" ? <>
          <section className="metrics"><Metric icon={MapPin} label="Active schemes" value={formatNumber(rows.length)} change={`${formatNumber(summary?.scheme_count ?? schemes.length)} total`} tone="mint"/><Metric icon={Zap} label="Estimated savings" value={savings === undefined ? "—" : `₹${formatNumber(savings)}`} change="last 30 days" tone="amber"/><Metric icon={Gauge} label="Water efficiency" value={efficiency === undefined ? "—" : `${formatNumber(efficiency, 1)}%`} change={summary ? "latest audits" : "sign in to view"} tone="sky"/><Metric icon={AlertTriangle} label="Open alerts" value={summary ? formatNumber(summary.open_alert_count) : "—"} change={summary ? "audit findings" : "sign in to view"} tone="rose" down/></section>
          <section className="dashboard-grid top-grid"><article className="card panel"><div className="panel-head"><div><h2>Latest audited efficiency</h2><p>Most recent water balance recorded per scheme</p></div><span className="data-chip">{chartData.length} audited</span></div>{chartData.length ? <><div className="chart-legend"><span><i className="need-dot"/>Efficiency (%)</span><small>from stored audits</small></div><div className="chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}><defs><linearGradient id="efficiencyFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#60a88d" stopOpacity={.22}/><stop offset="100%" stopColor="#60a88d" stopOpacity={0}/></linearGradient></defs><CartesianGrid vertical={false} stroke="#e9efeb" strokeDasharray="3 4"/><XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: "#89978f", fontSize: 10 }} dy={8}/><YAxis domain={[0, 100]} axisLine={false} tickLine={false} tick={{ fill: "#89978f", fontSize: 10 }}/><Tooltip contentStyle={{ border: "1px solid #e3eae6", borderRadius: 10, fontSize: 11 }} formatter={(value) => [`${value}%`, "Efficiency"]}/><Area type="monotone" dataKey="efficiency" stroke="#4c9a80" strokeWidth={2.3} fill="url(#efficiencyFill)"/></AreaChart></ResponsiveContainer></div></> : <div className="empty-state"><Gauge size={20}/><p>{user ? "No water balance audits are recorded yet." : "Sign in as an official to see audit and efficiency data."}</p>{!user && <button className="text-link" onClick={() => setShowLogin(true)}>Official sign in <ArrowUpRight size={13}/></button>}</div>}</article>
            <article className="card panel map-panel"><div className="panel-head"><div><h2>Scheme locations</h2><p>{rows.length} live schemes in view</p></div><button className="more-button" onClick={() => setActive("Schemes")} aria-label="Open scheme directory"><MapPin size={17}/></button></div><SchemeMap rows={rows}/></article></section>
          <section className="dashboard-grid bottom-grid"><article className="card panel"><div className="panel-head"><div><h2>Scheme performance</h2><p>Live directory with latest audit status</p></div><button className="text-link" onClick={() => setActive("Schemes")}>View all <ArrowUpRight size={13}/></button></div><SchemeTable rows={[...rows].sort((a, b) => (a.efficiency ?? 101) - (b.efficiency ?? 101)).slice(0, 5)} onBalance={loadBalance} onDetail={openSchemeDetail}/></article><article className="card panel alerts-panel"><div className="panel-head"><div><h2>Needs attention <span className="count">{summary?.open_alert_count ?? "—"}</span></h2><p>Latest unresolved audit findings</p></div><button className="text-link" onClick={() => setActive("Alerts")}>View all <ArrowUpRight size={13}/></button></div>{summary ? <div className="alert-list">{visibleAlerts.slice(0, 4).map((item) => <AlertItem key={item.id} alert={item}/>)}{visibleAlerts.length === 0 && <p className="no-alerts"><Check size={16}/>No open alerts for this district</p>}</div> : <div className="empty-state compact"><ShieldCheck size={19}/><p>Sign in as an official to review audit alerts.</p><button className="text-link" onClick={() => setShowLogin(true)}>Sign in <ArrowUpRight size={13}/></button></div>}</article></section>
          <p className="sample-note"><i/>Live scheme directory. Audit and alert data is shown after official sign in.</p>
        </> : active === "Schemes" ? <section className="card panel"><div className="panel-head"><div><h2>Schemes ({rows.length})</h2><p>District, location, pump count, and latest water audit</p></div><label className="search-field"><Search size={15}/><input value={schemeSearch} onChange={(event) => setSchemeSearch(event.target.value)} placeholder="Search schemes"/></label></div><SchemeTable rows={rows.filter((item) => `${item.name} ${item.district_name}`.toLowerCase().includes(schemeSearch.toLowerCase()))} onBalance={loadBalance} onDetail={openSchemeDetail}/>{waterBalance && <WaterBalanceCard balance={waterBalance}/ >}{balanceBusy && <p className="loading-note">Loading water balance…</p>}</section> : active === "Scheme detail" ? <SchemeDetailPanel canManage={canManage} onSignIn={() => setShowLogin(true)} detail={schemeDetail} busy={schemeDetailBusy} error={schemeDetailError} onBack={() => setActive("Schemes")} onSchedules={() => setActive("Schedules")} onRefresh={loadSchemeDetail}/> : active === "Schedules" ? <section className="card panel"><div className="panel-head"><div><h2>Schedule planner</h2><p>View the current plan or generate an optimized schedule</p></div><CalendarDays size={19} color="#548d75"/></div><div className="planner-controls"><label>Scheme<select value={currentSchemeId} onChange={(event) => { setSelectedScheme(event.target.value); setScheduleResult(null); }}><option value="">Choose a scheme</option>{rows.map((item) => <option value={item.id} key={item.id}>{item.name} · {item.district_name}</option>)}</select></label><label>Start date<input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)}/></label><label>Days<select value={scheduleDays} onChange={(event) => setScheduleDays(Number(event.target.value))}><option value={1}>1 day</option><option value={3}>3 days</option><option value={7}>7 days</option><option value={14}>14 days</option></select></label><button className="primary-button" disabled={!canManage || !currentSchemeId || scheduleBusy} onClick={generateSchedule}>{scheduleBusy ? "Generating…" : "Generate schedule"}</button></div>{!canManage && <div className="info-banner"><ShieldCheck size={16}/>Sign in with an official or admin account to generate schedules. Existing schedules are visible without signing in.<button className="text-link" onClick={() => setShowLogin(true)}>Sign in</button></div>}{scheduleResult && <div className="result-banner"><Check size={16}/><span>Plan saved · ₹{formatNumber(scheduleResult.optimized_cost)} estimated cost · {formatNumber(scheduleResult.savings_pct, 1)}% savings · {formatNumber(scheduleResult.unmet_volume_m3, 1)} m³ unmet demand</span></div>}<div className="table-scroll"><table><thead><tr><th>DATE</th><th>PUMP</th><th>TIME</th><th>PLANNED VOLUME</th><th>EST. COST</th><th>STATUS</th></tr></thead><tbody>{schedules.map((item) => <tr key={item.id}><td>{item.date}</td><td>{item.pump_name}</td><td>{item.start_time.slice(0, 5)}–{item.end_time.slice(0, 5)}</td><td>{formatNumber(item.planned_volume_m3, 1)} m³</td><td>₹{formatNumber(item.planned_cost, 2)}</td><td><span className="status healthy">{item.status}</span></td></tr>)}</tbody></table>{!schedules.length && <div className="empty-state"><CalendarDays size={20}/><p>No saved schedule for this scheme and date range.</p></div>}</div></section> : active === "Copilot" ? <CopilotPanel canManage={canManage} onSignIn={() => setShowLogin(true)} messages={chatMessages} input={chatInput} setInput={setChatInput} onSend={submitCopilotQuestion} busy={chatBusy} districts={districts} schemes={rows} reportBusy={reportBusy} reportResult={reportResult} onReport={requestCopilotReport} language={copilotLanguage} setLanguage={setCopilotLanguage}/> : active === "Operator demo" ? <OperatorSimulator canManage={canManage} onSignIn={() => setShowLogin(true)} schemes={rows} selectedScheme={currentSchemeId} setSelectedScheme={setSelectedScheme} pumpCode={pumpCode} setPumpCode={setPumpCode} runHours={runHours} setRunHours={setRunHours} energyKwh={energyKwh} setEnergyKwh={setEnergyKwh} canalLevel={canalLevel} setCanalLevel={setCanalLevel} messageChannel={messageChannel} setMessageChannel={setMessageChannel} onSubmit={submitSimulatedLog} busy={simulatorBusy} result={simulatorResult} messages={messages} onRefresh={loadMessages}/> : <section className="card panel"><div className="panel-head"><div><h2>Audit alerts</h2><p>{visibleAlerts.length} items · {user ? "official review" : "sign in to view details"}</p></div><label className="district-filter"><select value={alertFilter} onChange={(event) => setAlertFilter(event.target.value)} aria-label="Filter alerts"><option value="open">Open alerts</option><option value="resolved">Resolved alerts</option><option value="all">All alerts</option></select><ChevronDown size={13}/></label></div>{user ? <div className="full-alert-list">{visibleAlerts.map((item) => <AlertItem key={item.id} alert={item} onResolve={canManage ? resolveAlert : null} busy={busyAlert === item.id}/>)}{!visibleAlerts.length && <div className="empty-state"><Check size={20}/><p>No alerts match this filter.</p></div>}</div> : <div className="empty-state"><ShieldCheck size={21}/><p>Alert records are available to signed-in officials and administrators.</p><button className="primary-button" onClick={() => setShowLogin(true)}><LogIn size={15}/>Official sign in</button></div>}</section>}
      </div>
    </main>{menuOpen && <button className="scrim" onClick={() => setMenuOpen(false)} aria-label="Close navigation"/>}{toast && <div className="toast"><Check size={15}/>{toast}</div>}{showLogin && <LoginDialog onClose={() => { setShowLogin(false); setLoginError(""); }} onLogin={signIn} busy={loginBusy} error={loginError}/>}
  </div>;
}

function SchemeDetailPanel({ canManage, onSignIn, detail, busy, error, onBack, onSchedules, onRefresh }) {
  if (!canManage) return <section className="card panel"><div className="empty-state"><ShieldCheck size={22}/><h2>Official sign-in required</h2><p>Water audits, pump logs, schedules, and alerts are protected operational data.</p><button className="primary-button" onClick={onSignIn}><LogIn size={15}/>Sign in</button></div></section>;
  if (busy && !detail) return <section className="card panel"><div className="empty-state"><Activity size={20}/><p>Loading scheme records…</p></div></section>;
  if (error && !detail) return <section className="card panel"><div className="empty-state"><AlertTriangle size={20}/><p>{error}</p><button className="text-link" onClick={onRefresh}>Retry</button></div></section>;
  if (!detail) return null;

  const { scheme, balance, schedules, logs, alerts } = detail;
  const daily = new Map();
  for (const log of logs) {
    const point = daily.get(log.date) ?? { date: log.date, run_hours: 0, energy_kwh: 0 };
    point.run_hours += Number(log.run_hours);
    point.energy_kwh += Number(log.energy_kwh);
    daily.set(log.date, point);
  }
  const operationData = [...daily.values()].sort((a, b) => a.date.localeCompare(b.date));
  const pumpTotals = logs.reduce((totals, log) => {
    const pump = totals.get(log.pump_name) ?? { name: log.pump_name, run_hours: 0, energy_kwh: 0, entries: 0 };
    pump.run_hours += Number(log.run_hours);
    pump.energy_kwh += Number(log.energy_kwh);
    pump.entries += 1;
    totals.set(log.pump_name, pump);
    return totals;
  }, new Map());

  return <div className="scheme-detail-layout">
    <section className="card panel scheme-detail-heading">
      <div className="scheme-detail-actions"><button className="text-link" onClick={onBack}>← Back to schemes</button><button className="more-button" onClick={onRefresh} aria-label="Refresh scheme detail"><Activity size={16}/></button></div>
      <div className="scheme-detail-title"><div><span className="eyebrow">{scheme.district_name} · {scheme.source_type} source</span><h2>{scheme.name}</h2><p>{formatNumber(scheme.command_area_ha, 1)} ha command area · {scheme.pump_count} pumps</p></div><Status state={balance ? (Number(balance.efficiency_pct) < 45 ? "critical" : Number(balance.efficiency_pct) < 70 ? "watch" : "healthy") : null}/></div>
    </section>
    {balance && <section className="metrics detail-metrics">
      <Metric icon={Waves} label="Pumped estimate" value={`${formatNumber(balance.pumped_m3, 1)} m³`} change={`${balance.period_start} to ${balance.period_end}`} tone="sky"/>
      <Metric icon={Gauge} label="Crop need" value={`${formatNumber(balance.crop_need_m3, 1)} m³`} change="monthly audit" tone="mint"/>
      <Metric icon={Activity} label="Efficiency" value={`${formatNumber(balance.efficiency_pct, 1)}%`} change="estimated delivery" tone="amber"/>
      <Metric icon={AlertTriangle} label="Deficit" value={`${formatNumber(balance.deficit_m3, 1)} m³`} change="estimated" tone="rose" down/>
    </section>}
    <div className="detail-chart-grid">
      <section className="card panel detail-chart-panel"><div className="panel-head"><div><h3>Monthly water balance</h3><p>Saved audit estimates · cubic metres</p></div><Waves size={18} color="#548d75"/></div>{balance ? <ResponsiveContainer width="100%" height={230}><BarChart data={[{ period: "Current month", pumped: Number(balance.pumped_m3), crop_need: Number(balance.crop_need_m3), delivered: Number(balance.delivered_est_m3) }]} margin={{ top: 10, right: 8, left: -14, bottom: 0 }}><CartesianGrid vertical={false} stroke="#e9efeb" strokeDasharray="3 4"/><XAxis dataKey="period" axisLine={false} tickLine={false} tick={{ fill: "#89978f", fontSize: 10 }}/><YAxis axisLine={false} tickLine={false} tick={{ fill: "#89978f", fontSize: 9 }}/><Tooltip formatter={(value) => [`${formatNumber(value, 1)} m³`]}/><Bar dataKey="pumped" name="Pumped" fill="#548d75" radius={[4, 4, 0, 0]}/><Bar dataKey="crop_need" name="Crop need" fill="#e2b85b" radius={[4, 4, 0, 0]}/><Bar dataKey="delivered" name="Delivered estimate" fill="#7eacd0" radius={[4, 4, 0, 0]}/></BarChart></ResponsiveContainer> : <div className="empty-state compact"><p>No saved water balance is available.</p></div>}</section>
      <section className="card panel detail-chart-panel"><div className="panel-head"><div><h3>Daily pump operation</h3><p>Latest 14 days · run hours and energy</p></div><Zap size={18} color="#c18f31"/></div>{operationData.length ? <ResponsiveContainer width="100%" height={230}><ComposedChart data={operationData} margin={{ top: 10, right: 8, left: -14, bottom: 0 }}><CartesianGrid vertical={false} stroke="#e9efeb" strokeDasharray="3 4"/><XAxis dataKey="date" tickFormatter={(value) => new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(`${value}T12:00:00Z`))} axisLine={false} tickLine={false} tick={{ fill: "#89978f", fontSize: 9 }}/><YAxis yAxisId="hours" axisLine={false} tickLine={false} tick={{ fill: "#89978f", fontSize: 9 }} label={{ value: "Hours", angle: -90, position: "insideLeft", fill: "#89978f", fontSize: 9 }}/><YAxis yAxisId="energy" orientation="right" axisLine={false} tickLine={false} tick={{ fill: "#89978f", fontSize: 9 }} label={{ value: "kWh", angle: 90, position: "insideRight", fill: "#89978f", fontSize: 9 }}/><Tooltip/><Bar yAxisId="hours" dataKey="run_hours" name="Run hours" fill="#548d75" radius={[3, 3, 0, 0]}/><Line yAxisId="energy" type="monotone" dataKey="energy_kwh" name="Energy (kWh)" stroke="#d39c3d" strokeWidth={2} dot={false}/></ComposedChart></ResponsiveContainer> : <div className="empty-state compact"><p>No pump logs were recorded in the last 14 days.</p></div>}</section>
    </div>
    <section className="card panel detail-record-panel"><div className="panel-head"><div><h3>Pump log summary</h3><p>Last 14 days · {logs.length} readings</p></div><Smartphone size={18} color="#548d75"/></div>{pumpTotals.size ? <div className="table-scroll"><table><thead><tr><th>PUMP</th><th>READINGS</th><th>RUN HOURS</th><th>ENERGY</th></tr></thead><tbody>{[...pumpTotals.values()].map((pump) => <tr key={pump.name}><td>{pump.name}</td><td>{pump.entries}</td><td>{formatNumber(pump.run_hours, 1)} h</td><td>{formatNumber(pump.energy_kwh, 1)} kWh</td></tr>)}</tbody></table></div> : <div className="empty-state compact"><p>No pump logs are available for this period.</p></div>}</section>
    <section className="card panel detail-record-panel"><div className="panel-head"><div><h3>Upcoming schedule</h3><p>Saved proposed runs for the next 7 days</p></div><CalendarDays size={18} color="#548d75"/></div>{schedules.length ? <div className="table-scroll"><table><thead><tr><th>DATE</th><th>PUMP</th><th>TIME</th><th>VOLUME</th><th>EST. COST</th></tr></thead><tbody>{schedules.map((item) => <tr key={item.id}><td>{item.date}</td><td>{item.pump_name}</td><td>{item.start_time.slice(0, 5)}–{item.end_time.slice(0, 5)}</td><td>{formatNumber(item.planned_volume_m3, 1)} m³</td><td>₹{formatNumber(item.planned_cost, 2)}</td></tr>)}</tbody></table></div> : <div className="empty-state compact"><p>No proposed schedule is saved for this week.</p><button className="text-link" onClick={onSchedules}>Open the schedule planner</button></div>}</section>
    <section className="card panel detail-record-panel"><div className="panel-head"><div><h3>Open alerts</h3><p>{alerts.length} unresolved findings for this scheme</p></div><ShieldCheck size={18} color="#548d75"/></div>{alerts.length ? <div className="full-alert-list">{alerts.map((item) => <AlertItem key={item.id} alert={item}/>)}</div> : <div className="empty-state compact"><Check size={18}/><p>No open alerts for this scheme.</p></div>}</section>
    <p className="detail-disclaimer">Water, efficiency, and loss values are estimates based on saved pump logs. Confirm field conditions before taking action.</p>
  </div>;
}

function SchemeTable({ rows, onBalance, onDetail }) {
  return <div className="table-scroll"><table><thead><tr><th>SCHEME</th><th>DISTRICT</th><th>PUMPS</th><th>EFFICIENCY</th><th>STATUS</th><th>AUDIT</th><th>DETAIL</th></tr></thead><tbody>{rows.map((scheme) => <tr key={scheme.id}><td><strong className="scheme-name">{scheme.name}<small>{scheme.source_type} source · {formatNumber(scheme.command_area_ha, 1)} ha</small></strong></td><td>{scheme.district_name}</td><td>{scheme.pump_count} pumps</td><td>{scheme.efficiency === null ? "—" : <div className="efficiency"><span><i className={scheme.state} style={{ width: `${scheme.efficiency}%` }}/></span><b>{formatNumber(scheme.efficiency)}%</b></div>}</td><td><Status state={scheme.state}/></td><td><button className="text-link" onClick={() => onBalance(scheme.id)}>Water balance</button></td><td><button className="text-link" onClick={() => onDetail(scheme.id)}>View detail</button></td></tr>)}</tbody></table>{!rows.length && <div className="empty-state"><MapPin size={20}/><p>No schemes match the current filter.</p></div>}</div>;
}

function CopilotPanel({ canManage, onSignIn, messages, input, setInput, onSend, busy, districts, schemes, reportBusy, reportResult, onReport, language, setLanguage }) {
  const [scope, setScope] = useState("district");
  const [reportDistrict, setReportDistrict] = useState("");
  const [reportScheme, setReportScheme] = useState("");
  const [period, setPeriod] = useState("month");
  const questions = [
    "Which schemes in Kalahandi had the highest estimated losses this month?",
    "Show open critical alerts in Ganjam.",
    "What does the water audit guidance say about estimated losses?",
  ];
  const downloadReport = () => {
    if (!reportResult?.markdown) return;
    const link = document.createElement("a");
    const url = URL.createObjectURL(new Blob([reportResult.markdown], { type: "text/markdown;charset=utf-8" }));
    link.href = url; link.download = "jalsetu-audit-report.md"; link.click(); URL.revokeObjectURL(url);
  };
  const generateReport = (event) => {
    event.preventDefault();
    const params = scope === "district"
      ? { district: reportDistrict || districts[0]?.name, period }
      : { scheme_id: Number(reportScheme || schemes[0]?.id), period };
    onReport(params);
  };
  if (!canManage) return <section className="card panel"><div className="empty-state"><MessageSquareText size={23}/><h2>Official sign-in required</h2><p>The copilot reads protected audit, alert, and schedule data. Sign in with an official or admin account to use it.</p><button className="primary-button" onClick={onSignIn}><LogIn size={15}/>Sign in</button></div></section>;
  return <div className="copilot-layout"><section className="card panel chat-panel"><div className="panel-head"><div><h2>Ask the JalSetu copilot</h2><p>Answers use saved audits, alerts, schedules, and operating guidance.</p></div><div className="copilot-language-control"><MessageSquareText size={19} color="#548d75"/><label><span>Reply language</span><select value={language} onChange={(event) => setLanguage(event.target.value)} aria-label="Copilot response language"><option value="auto">Auto</option><option value="en">English</option><option value="or">Odia</option></select></label></div></div><div className="chat-transcript" role="log" aria-live="polite">{!messages.length && <div className="chat-welcome"><span><Droplets size={20}/></span><strong>Ask a question about irrigation operations</strong><small>The copilot cites live records when available and says when data is missing.</small><div className="quick-questions">{questions.map((question) => <button key={question} onClick={() => onSend(null, question)}>{question}</button>)}</div></div>}{messages.map((message, index) => <article className={`chat-message ${message.role}`} key={`${message.role}-${index}`}><span className="chat-avatar">{message.role === "user" ? "You" : "J"}</span><div className="chat-message-body"><div className="chat-text">{message.content}</div>{message.sources?.length > 0 && <small className="chat-sources">Sources: {message.sources.join(", ")}</small>}{message.chart?.data?.length > 0 && <div className="copilot-chart"><h3>{message.chart.title}</h3><ResponsiveContainer width="100%" height={Math.max(160, message.chart.data.length * 36)}><BarChart data={message.chart.data} layout="vertical" margin={{ top: 4, right: 14, bottom: 4, left: 10 }}><CartesianGrid horizontal={false} stroke="#e9efeb" strokeDasharray="3 4"/><XAxis type="number" axisLine={false} tickLine={false} tick={{ fill: "#89978f", fontSize: 9 }}/><YAxis type="category" dataKey="label" width={105} axisLine={false} tickLine={false} tick={{ fill: "#66786e", fontSize: 9 }}/><Tooltip formatter={(value) => [`${formatNumber(value, 2)} ${message.chart.unit}`, message.chart.title]}/><Bar dataKey="value" fill="#4c9a80" radius={[0, 4, 4, 0]}/></BarChart></ResponsiveContainer></div>}</div></article>)}{busy && <article className="chat-message assistant"><span className="chat-avatar">J</span><div className="chat-message-body chat-pending">Checking the available records…</div></article>}</div><form className="chat-composer" onSubmit={(event) => onSend(event)}><textarea value={input} onChange={(event) => setInput(event.target.value)} placeholder="Ask about losses, alerts, schedules, or audit rules…" rows={2} maxLength={2000} disabled={busy}/><button className="primary-button" disabled={busy || !input.trim()} aria-label="Send question"><Send size={15}/>{busy ? "Working…" : "Ask"}</button></form><p className="copilot-note">Advisory only. Loss and water-efficiency figures are estimates from pump logs.</p></section><aside className="card panel report-panel"><div className="panel-head"><div><h2>Audit report</h2><p>Create a Markdown report from saved audit records.</p></div><FileDown size={18} color="#548d75"/></div><form className="report-form" onSubmit={generateReport}><label>Report scope<select value={scope} onChange={(event) => setScope(event.target.value)}><option value="district">District</option><option value="scheme">Scheme</option></select></label>{scope === "district" ? <label>District<select value={reportDistrict || districts[0]?.name || ""} onChange={(event) => setReportDistrict(event.target.value)} required>{districts.map((district) => <option value={district.name} key={district.id}>{district.name}</option>)}</select></label> : <label>Scheme<select value={reportScheme || schemes[0]?.id || ""} onChange={(event) => setReportScheme(event.target.value)} required>{schemes.map((scheme) => <option value={scheme.id} key={scheme.id}>{scheme.name} · {scheme.district_name}</option>)}</select></label>}<label>Period<select value={period} onChange={(event) => setPeriod(event.target.value)}><option value="week">Last 7 days</option><option value="month">Last 30 days</option></select></label><button className="primary-button" disabled={reportBusy || (!districts.length && scope === "district") || (!schemes.length && scope === "scheme")}><FileDown size={15}/>{reportBusy ? "Building report…" : "Generate report"}</button></form>{reportResult && <div className="report-result"><div className="report-result-head"><div><strong>{reportResult.scope}</strong><small>{reportResult.balance_count} saved balances · {reportResult.alert_count} alerts</small></div><button className="text-link" onClick={downloadReport}>Download .md</button></div><pre>{reportResult.markdown}</pre></div>}</aside></div>;
}

function OperatorSimulator({ canManage, onSignIn, schemes, selectedScheme, setSelectedScheme, pumpCode, setPumpCode, runHours, setRunHours, energyKwh, setEnergyKwh, canalLevel, setCanalLevel, messageChannel, setMessageChannel, onSubmit, busy, result, messages, onRefresh }) {
  if (!canManage) return <section className="card panel"><div className="empty-state"><Smartphone size={23}/><h2>Official sign-in required</h2><p>The simulator writes sample readings to a real scheme's pump log. Sign in with an official or admin account to use it.</p><button className="primary-button" onClick={onSignIn}><LogIn size={15}/>Sign in</button></div></section>;
  return <div className="simulator-layout"><section className="card panel simulator-panel"><div className="panel-head"><div><h2>Send a simulated operator reading</h2><p>This follows the same parser and saves an inbound message plus a PumpLog.</p></div><Smartphone size={19} color="#548d75"/></div><form className="simulator-form" onSubmit={onSubmit}><label>Scheme<select value={selectedScheme} onChange={(event) => setSelectedScheme(event.target.value)} required><option value="">Choose a scheme</option>{schemes.map((scheme) => <option value={scheme.id} key={scheme.id}>{scheme.name} · {scheme.district_name}</option>)}</select></label><div className="simulator-input-grid"><label>Pump code<input value={pumpCode} onChange={(event) => setPumpCode(event.target.value)} placeholder="P1" required/></label><label>Run hours<input type="number" min="0" max="24" step="0.01" value={runHours} onChange={(event) => setRunHours(event.target.value)} required/></label><label>Energy (kWh)<input type="number" min="0" step="0.01" value={energyKwh} onChange={(event) => setEnergyKwh(event.target.value)} required/></label><label>Canal level (m)<input type="number" min="0" step="0.01" value={canalLevel} onChange={(event) => setCanalLevel(event.target.value)}/></label></div><label>Channel<select value={messageChannel} onChange={(event) => setMessageChannel(event.target.value)}><option value="sms">SMS</option><option value="whatsapp">WhatsApp</option></select></label><div className="message-preview"><small>Message preview</small><code>LOG {pumpCode || "P1"} {runHours || "0"} {energyKwh || "0"}{canalLevel ? ` ${canalLevel}` : ""}</code></div><button className="primary-button" disabled={busy || !selectedScheme}><Send size={15}/>{busy ? "Recording…" : "Send simulated message"}</button></form>{result && <div className="sim-result"><Check size={16}/><div><strong>Reading recorded for {result.log.pump_name}</strong><small>{result.log.run_hours} h · {result.log.energy_kwh} kWh · {result.log.date}</small><small>Reply saved to outbox: {result.confirmation.status}</small></div></div>}</section><section className="card panel message-history"><div className="panel-head"><div><h2>Message history</h2><p>Latest inbound readings and delivery status</p></div><button className="more-button" onClick={onRefresh} aria-label="Refresh message history"><Activity size={16}/></button></div><div className="message-history-list">{messages.map((message) => <article className="message-card" key={message.id}><header><span className={`message-tag ${message.direction === "in" ? "inbound" : "outbound"}`}>{message.direction === "in" ? "IN" : "OUT"}</span><strong>{message.phone || "Operator"}</strong><span className={`message-status ${message.status}`}>{message.status}</span></header><p>{message.body}</p><time>{new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" }).format(new Date(message.created_at))}</time></article>)}{!messages.length && <div className="empty-state"><Activity size={18}/><p>No messages recorded yet.</p></div>}</div></section></div>;
}

function WaterBalanceCard({ balance }) {
  return <div className="water-balance-card"><div><span>Water balance · {balance.period_start} to {balance.period_end}</span><strong>{balance.scheme_name}</strong></div><div><small>Pumped</small><b>{formatNumber(balance.pumped_m3, 1)} m³</b></div><div><small>Crop need</small><b>{formatNumber(balance.crop_need_m3, 1)} m³</b></div><div><small>Efficiency</small><b>{formatNumber(balance.efficiency_pct, 1)}%</b></div><div><small>Deficit</small><b>{formatNumber(balance.deficit_m3, 1)} m³</b></div></div>;
}

export default App;
