import { useMemo, useState } from "react";
import { Activity, AlertTriangle, ArrowDownRight, ArrowUpRight, CalendarDays, Check, ChevronDown, CircleHelp, Droplets, FileDown, Gauge, LayoutDashboard, MapPin, Menu, MessageSquareText, Search, Settings2, ShieldCheck, Waves, Zap } from "lucide-react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import "./App.css";

const districts = ["All districts", "Kalahandi", "Bargarh", "Ganjam"];
const schemes = [
  {id:"KAL-01",name:"Mukhiguda Lift",district:"Kalahandi",lat:19.706,lon:83.172,efficiency:82,state:"healthy",pumps:4,saved:12.4},
  {id:"KAL-02",name:"Karlapat East",district:"Kalahandi",lat:19.766,lon:83.304,efficiency:39,state:"critical",pumps:3,saved:4.2},
  {id:"KAL-03",name:"Junagarh North",district:"Kalahandi",lat:19.859,lon:82.932,efficiency:67,state:"watch",pumps:2,saved:8.1},
  {id:"BAR-01",name:"Attabira Lift",district:"Bargarh",lat:21.344,lon:83.612,efficiency:74,state:"healthy",pumps:3,saved:10.8},
  {id:"BAR-02",name:"Padampur Main",district:"Bargarh",lat:20.999,lon:83.066,efficiency:52,state:"watch",pumps:2,saved:5.6},
  {id:"BAR-03",name:"Bheden Canal",district:"Bargarh",lat:21.194,lon:83.824,efficiency:88,state:"healthy",pumps:4,saved:14.1},
  {id:"GAN-01",name:"Surada Lift",district:"Ganjam",lat:19.759,lon:84.431,efficiency:61,state:"watch",pumps:2,saved:7.3},
  {id:"GAN-02",name:"Rushikulya West",district:"Ganjam",lat:19.526,lon:84.884,efficiency:79,state:"healthy",pumps:3,saved:11.7},
];
const waterData=[{day:"Mon",need:920,pumped:840},{day:"Tue",need:880,pumped:910},{day:"Wed",need:950,pumped:790},{day:"Thu",need:790,pumped:760},{day:"Fri",need:860,pumped:920},{day:"Sat",need:740,pumped:700},{day:"Sun",need:800,pumped:830}];
const alerts=[
  {kind:"critical",title:"Possible over-pumping",detail:"Karlapat East · Pump P2",time:"18 min ago",district:"Kalahandi"},
  {kind:"warning",title:"Operator log missing",detail:"Padampur Main · 2 days",time:"1 hr ago",district:"Bargarh"},
  {kind:"info",title:"Energy use above rated",detail:"Surada Lift · Pump P1",time:"3 hrs ago",district:"Ganjam"},
];
const navigation=[["Overview",LayoutDashboard],["Schemes",MapPin],["Schedules",CalendarDays],["Alerts",ShieldCheck],["Copilot",MessageSquareText]];

function Metric({icon:Icon,label,value,change,tone,down}) {
  return <article className="metric card"><div className="metric-label"><span className={"metric-icon "+tone}><Icon size={17}/></span>{label}<CircleHelp className="help-icon" size={14}/></div><strong className="metric-value">{value}</strong><div className="metric-change"><span className={down?"change-warn":""}>{down?<ArrowDownRight size={14}/>:<ArrowUpRight size={14} />}{change}</span><small>vs last 7 days</small></div></article>;
}
function SchemeMap({rows}) {
  return <div className="map-wrap"><MapContainer center={[20.25,83.7]} zoom={7} scrollWheelZoom={false} zoomControl={false}><TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/>{rows.map((s)=>{const color=s.state==="critical"?"#ce6955":s.state==="watch"?"#d29b37":"#438b71";return <CircleMarker key={s.id} center={[s.lat,s.lon]} radius={8} pathOptions={{color,fillColor:color,fillOpacity:.9,weight:2}}><Popup><b>{s.name}</b><br/>{s.district} · {s.efficiency}% efficiency</Popup></CircleMarker>;})}</MapContainer><div className="map-legend"><span><i className="healthy"/>Healthy</span><span><i className="watch"/>Monitor</span><span><i className="critical"/>Action needed</span></div><span className="map-caption">Sample locations</span></div>;
}
function AlertItem({alert}) {
  const Icon=alert.kind==="critical"?AlertTriangle:alert.kind==="warning"?Activity:Zap;
  return <div className="alert-row"><span className={"alert-icon "+alert.kind}><Icon size={15}/></span><div className="alert-copy"><strong>{alert.title}</strong><small>{alert.detail}</small></div><time>{alert.time}</time></div>;
}
function App() {
  const [district,setDistrict]=useState("All districts");
  const [active,setActive]=useState("Overview");
  const [menuOpen,setMenuOpen]=useState(false);
  const [toast,setToast]=useState("");
  const rows=useMemo(()=>district==="All districts"?schemes:schemes.filter((s)=>s.district===district),[district]);
  const visibleAlerts=district==="All districts"?alerts:alerts.filter((a)=>a.district===district);
  const efficiency=Math.round(rows.reduce((sum,s)=>sum+s.efficiency,0)/rows.length);
  const saved=rows.reduce((sum,s)=>sum+s.saved,0).toFixed(1);
  const date=new Intl.DateTimeFormat("en-IN",{weekday:"long",day:"numeric",month:"long",timeZone:"Asia/Kolkata"}).format(new Date());
  function exportNotice(){setToast("Report export will be connected after the API is ready.");window.setTimeout(()=>setToast(""),3000);}
  const titles={Schemes:"Scheme directory",Schedules:"Pump schedules",Alerts:"Alert center",Copilot:"Water audit copilot"};
  const copy={Schemes:"Review scheme performance and open a scheme profile.",Schedules:"Daily schedules will appear when the scheduler API is connected.",Alerts:"Review, filter, and resolve water and pump alerts.",Copilot:"Ask questions about scheme performance when the copilot API is connected."};
  return <div className="app-shell">
    <aside className={"sidebar "+(menuOpen?"open":"")}><div className="brand"><span className="brand-mark"><Droplets size={21} fill="currentColor"/></span><span className="brand-name">PUMP<span>COPILOT</span></span><button className="close-menu" onClick={()=>setMenuOpen(false)} aria-label="Close menu"><Menu size={18}/></button></div><p className="nav-caption">IRRIGATION OPERATIONS</p><nav aria-label="Main navigation">{navigation.map(([name,Icon])=><button key={name} className={"nav-link "+(active===name?"selected":"")} onClick={()=>{setActive(name);setMenuOpen(false);}}><Icon size={18}/><span>{name}</span>{name==="Alerts"&&<b>3</b>}</button>)}</nav><div className="sidebar-bottom"><div className="advisory"><ShieldCheck size={17}/><div><strong>Advisory mode</strong><small>Operators make final decisions.</small></div></div><button className="nav-link settings"><Settings2 size={18}/>Settings</button><div className="profile"><span className="avatar">AO</span><div><strong>Admin Officer</strong><small>District operations</small></div><ChevronDown size={14}/></div></div></aside>
    <main className="main-area"><header className="topbar"><button className="mobile-menu" onClick={()=>setMenuOpen(true)} aria-label="Open menu"><Menu size={20}/></button><div className="breadcrumbs"><span>Operations</span><i>/</i><strong>{active}</strong></div><div className="top-actions"><span className="date"><CalendarDays size={15}/>{date}</span><button className="search-button" aria-label="Search"><Search size={17}/></button><span className="top-avatar">AO</span></div></header>
      <div className="content"><section className="page-head"><div><span className="eyebrow">ODISHA LIFT IRRIGATION</span><h1>{active==="Overview"?"Good morning, Officer":titles[active]}</h1><p>{active==="Overview"?"Here’s the latest across your irrigation schemes.":copy[active]}</p></div><div className="head-actions"><label className="district-filter"><MapPin size={15}/><select value={district} onChange={(e)=>setDistrict(e.target.value)} aria-label="Filter by district">{districts.map((d)=><option key={d}>{d}</option>)}</select><ChevronDown size={13}/></label><button className="primary-button" onClick={exportNotice}><FileDown size={15}/>Export report</button></div></section>
      {active==="Overview"?<>
        <section className="metrics"><Metric icon={MapPin} label="Active schemes" value={String(rows.length).padStart(2,"0")} change="+2" tone="mint"/><Metric icon={Zap} label="Energy saved" value={saved+" MWh"} change="14.8%" tone="amber"/><Metric icon={Gauge} label="Water efficiency" value={efficiency+"%"} change="+3.2%" tone="sky"/><Metric icon={AlertTriangle} label="Open alerts" value={String(visibleAlerts.length).padStart(2,"0")} change="1 new" tone="rose" down/></section>
        <section className="dashboard-grid top-grid"><article className="card panel"><div className="panel-head"><div><h2>Water balance</h2><p>Estimated pumped volume vs. crop need</p></div><button className="period">Last 7 days <ChevronDown size={13}/></button></div><div className="chart-legend"><span><i className="need-dot"/>Crop need</span><span><i className="pumped-dot"/>Pumped estimate</span><small>m³ / day</small></div><div className="chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={waterData} margin={{top:8,right:8,left:-20,bottom:0}}><defs><linearGradient id="needFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#60a88d" stopOpacity={.2}/><stop offset="100%" stopColor="#60a88d" stopOpacity={0}/></linearGradient><linearGradient id="pumpedFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#e1a544" stopOpacity={.18}/><stop offset="100%" stopColor="#e1a544" stopOpacity={0}/></linearGradient></defs><CartesianGrid vertical={false} stroke="#e9efeb" strokeDasharray="3 4"/><XAxis dataKey="day" axisLine={false} tickLine={false} tick={{fill:"#89978f",fontSize:11}} dy={8}/><YAxis axisLine={false} tickLine={false} tick={{fill:"#89978f",fontSize:10}}/><Tooltip contentStyle={{border:"1px solid #e3eae6",borderRadius:10,fontSize:11}} formatter={(v,name)=>[v+" m³",name==="need"?"Crop need":"Pumped estimate"]}/><Area type="monotone" dataKey="need" stroke="#4c9a80" strokeWidth={2.3} fill="url(#needFill)"/><Area type="monotone" dataKey="pumped" stroke="#dfa23c" strokeWidth={2.3} fill="url(#pumpedFill)"/></AreaChart></ResponsiveContainer></div></article>
          <article className="card panel map-panel"><div className="panel-head"><div><h2>Scheme locations</h2><p>{rows.length} schemes across Odisha</p></div><button className="more-button" aria-label="Map options"><Menu size={17}/></button></div><SchemeMap rows={rows}/></article></section>
        <section className="dashboard-grid bottom-grid"><article className="card panel"><div className="panel-head"><div><h2>Scheme performance</h2><p>Water efficiency by scheme</p></div><button className="text-link" onClick={()=>setActive("Schemes")}>View all <ArrowUpRight size={13}/></button></div><div className="table-scroll"><table><thead><tr><th>SCHEME</th><th>DISTRICT</th><th>PUMPS</th><th>EFFICIENCY</th><th>STATUS</th></tr></thead><tbody>{[...rows].sort((a,b)=>a.efficiency-b.efficiency).slice(0,5).map((s)=><tr key={s.id}><td><strong className="scheme-name">{s.name}<small>{s.id}</small></strong></td><td>{s.district}</td><td>{s.pumps} pumps</td><td><div className="efficiency"><span><i className={s.state} style={{width:s.efficiency+"%"}}/></span><b>{s.efficiency}%</b></div></td><td><span className={"status "+s.state}><i/>{s.state==="healthy"?"Healthy":s.state==="watch"?"Monitor":"Action needed"}</span></td></tr>)}</tbody></table></div></article><article className="card panel alerts-panel"><div className="panel-head"><div><h2>Needs attention <span className="count">{visibleAlerts.length}</span></h2><p>Recent alerts requiring review</p></div><button className="text-link" onClick={()=>setActive("Alerts")}>View all <ArrowUpRight size={13}/></button></div><div className="alert-list">{visibleAlerts.length?visibleAlerts.map((a)=><AlertItem key={a.title} alert={a}/>):<p className="no-alerts"><Check size={16}/>No open alerts for this district</p>}</div><div className="updated"><i/>Updated just now</div></article></section>
        <p className="sample-note"><i/>Demo view uses synthetic data. Pumped volume is estimated from run hours and rated discharge.</p>
      </>:<section className="placeholder card"><span><Waves size={24}/></span><h2>{titles[active]}</h2><p>{copy[active]}</p><small>UI scaffold · API connection pending</small></section>}</div>
    </main>{menuOpen&&<button className="scrim" onClick={()=>setMenuOpen(false)} aria-label="Close navigation"/>}{toast&&<div className="toast"><Check size={15}/>{toast}</div>}
  </div>;
}
export default App;