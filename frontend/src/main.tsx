import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Truck,
  MapPin,
  IndianRupee,
  Leaf,
  PackageCheck,
  Route,
  BarChart3,
  ShieldAlert,
  RefreshCw,
  Calculator,
  Radio,
  Mic,
  Building2,
  ClipboardList,
  Bell,
  LogOut,
  Plus,
  CheckCircle2,
  Clock,
  FileText,
} from "lucide-react";
import {
  MapContainer,
  TileLayer,
  Marker,
  Polyline,
  Popup,
} from "react-leaflet";
import "leaflet/dist/leaflet.css";
import "./style.css";
import { bookingAction, csvCell } from "./logic";
import { Itinerary, PlanDetails } from "./PlanDetails";
import { NAV_LABELS, UI_TEXT, type Lang } from "./i18n";
import { DocumentsPanel } from "./DocumentsPanel";
import { StrategyChart } from "./StrategyChart";
import { AccountPanel } from "./AccountPanel";

const RAW_API = import.meta.env.VITE_API_URL;
const API = RAW_API === undefined ? "http://127.0.0.1:8000" : RAW_API;
const wsBase = () =>
  API
    ? API.replace(/^http/, "ws")
    : `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}`;
const cities: any = {
  Vijayawada: [16.5062, 80.648],
  Hyderabad: [17.385, 78.4867],
  Nandigama: [16.7715, 80.285],
  Suryapet: [17.1405, 79.6236],
  Chennai: [13.0827, 80.2707],
  Warangal: [17.9689, 79.5941],
  Bengaluru: [12.9716, 77.5946],
  Visakhapatnam: [17.6868, 83.2185],
};
function cityInput(obj: any, set: any, key: string, prefix: string) {
  return (
    <select
      value={obj[key]}
      onChange={(e) => {
        const city = e.target.value;
        set({
          ...obj,
          [key]: city,
          [prefix + "_lat"]: cities[city][0],
          [prefix + "_lon"]: cities[city][1],
        });
      }}
    >
      {Object.keys(cities).map((c) => (
        <option key={c}>{c}</option>
      ))}
    </select>
  );
}

import { LoadRow, type Rec } from "./LoadRow";
type Tab =
  | "overview"
  | "operations"
  | "loads"
  | "shipments"
  | "bookings"
  | "earnings"
  | "reports"
  | "forecast"
  | "tracking"
  | "admin";

async function readResult(r: Response) {
  if (r.ok) return r.json();
  const raw = await r.text();
  let detail;
  try {
    detail = JSON.parse(raw).detail;
  } catch {}
  if (Array.isArray(detail))
    detail = detail
      .map((issue) => issue.loc.slice(1).join(" ") + " · " + issue.msg)
      .join(" / ");
  throw new Error(
    typeof detail === "string"
      ? detail
      : r.status === 429
        ? "Too many requests. Try again in one minute."
        : "Request failed (" + r.status + "). Please retry.",
  );
}

async function get(path: string, token?: string) {
  const r = await fetch(API + path, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  return readResult(r);
}
async function post(
  path: string,
  body: any,
  token?: string,
  extra: Record<string, string> = {},
) {
  const r = await fetch(API + path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...extra,
    },
    body: JSON.stringify(body),
  });
  return readResult(r);
}
async function patch(path: string, body: any, token: string) {
  const r = await fetch(API + path, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(body),
  });
  return readResult(r);
}

function App() {
  const [trip, setTrip] = useState<any>();
  const [choices, setChoices] = useState<any[]>([]);
  const [tab, setTab] = useState<Tab>("overview");
  const [data, setData] = useState<any>();
  const [recs, setRecs] = useState<Rec[]>([]);
  const [meta, setMeta] = useState<any>();
  const [token, setToken] = useState("");
  const session = useRef("");
  const [account, setAccount] = useState("");
  const [pending, setPending] = useState(true);
  const [vehicleNames, setVehicleNames] = useState<Record<string, string>>({});
  const signOut = async () => {
    sequence.current++;
    const last = session.current;
    session.current = "";
    setToken("");
    setAccount("");
    setData(undefined);
    setTrip(undefined);
    setRecs([]);
    setChoices([]);
    setShowAuth(true);
    setPending(false);
    setError("");
    if (last)
      try {
        await post("/api/v1/auth/logout", { refresh_token: last }, token);
      } catch {
        setError("Signed out locally. Could not confirm server sign-out.");
      }
  };
  const [role, setRole] = useState("truck_owner");
  const [lang, setLang] = useState<Lang>("en");
  const t = UI_TEXT[lang] || UI_TEXT.en;
  const [weights, setWeights] = useState({ route_weight: 0.4, profit_weight: 0.4 });
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const [error, setError] = useState("");
  const [voice, setVoice] = useState(false);
  const [showAuth, setShowAuth] = useState(false);
  const [showAccount, setShowAccount] = useState(false);
  const [calc, setCalc] = useState({
    distance_km: 250,
    empty_distance_km: 250,
    revenue: 16000,
    mileage_loaded: 4,
    diesel_price: 95,
  });
  const [calcResult, setCalcResult] = useState<any>();
  const sequence = useRef(0);
  const refresh = async (
    authToken = token,
    id?: string,
    w = weights,
  ) => {
    if (!authToken) return;
    const current = ++sequence.current;
    try {
      setError("");
      const [summary, trips, metadata, vehicles] = await Promise.all([
        get("/api/v1/analytics/summary", authToken),
        get("/api/v1/trips", authToken),
        get("/api/v1/forecast/model-metadata"),
        get("/api/v1/vehicles", authToken),
      ]);
      const selectedTrip = trips.find((a: any) => a.id === id) || trips[0];
      if (current !== sequence.current) return;
      setVehicleNames(
        Object.fromEntries(vehicles.map((v: any) => [v.id, v.name])),
      );
      setTrip(selectedTrip);
      setChoices(trips);
      setData(summary);
      setMeta(metadata);
      const recs = selectedTrip
        ? await get(
            `/api/v1/trips/${selectedTrip.id}/recommendations?route_weight=${w.route_weight}&profit_weight=${w.profit_weight}`,
            authToken,
          )
        : [];
      if (current === sequence.current) setRecs(recs);
    } catch {
      if (current === sequence.current)
        setError(
          "Unable to refresh records. Check API access or sign in again.",
        );
    } finally {
      if (current === sequence.current) setPending(false);
    }
  };
  useEffect(() => {
    if (import.meta.env.VITE_DEMO === "false") {
      setPending(false);
      setShowAuth(true);
      return;
    }
    post("/api/v1/auth/login", {
      email: "owner@returnload.local",
      password: "demo123",
    })
      .then(handleLogin)
      .catch(() => {
        setPending(false);
        setShowAuth(true);
        setError("Demo unavailable. Check the server or sign in.");
      });
  }, []);
  const calculate = () =>
    post("/api/v1/analytics/costs", { ...calc })
      .then(setCalcResult)
      .catch(() => setError("Unable to calculate costs"));
  const switchRole = async (next: string) => {
    const emails: any = {
      truck_owner: "owner@returnload.local",
      shipper: "shipper@returnload.local",
      admin: "admin@returnload.local",
    };
    try {
      const x = await post("/api/v1/auth/login", {
        email: emails[next],
        password: "demo123",
      });
      handleLogin(x);
    } catch (e) {
      setError("Unable to switch demo role.");
    }
  };
  const startVoice = () => {
    const Recognition =
      (window as any).SpeechRecognition ||
      (window as any).webkitSpeechRecognition;
    if (!Recognition) {
      setError(
        "Browser voice recognition is unavailable; use the text navigation.",
      );
      return;
    }
    const recognition = new Recognition();
    recognition.lang =
      lang === "te" ? "te-IN" : lang === "hi" ? "hi-IN" : "en-IN";
    recognition.onresult = (event: any) => {
      const phrase = event.results[0][0].transcript.toLowerCase();
      if (/earning|आय|ఆదాయ/.test(phrase)) setTab("earnings");
      else if (/load|माल|సరుకు/.test(phrase))
        setTab(role === "shipper" ? "shipments" : "loads");
      else if (/tracking|स्थान|స్థానం/.test(phrase))
        setTab(role === "shipper" ? "bookings" : "tracking");
      else if (/report|रिपोर्ट|నివేదిక/.test(phrase)) setTab("reports");
      else
        setError(
          `Heard “${phrase}”. Please confirm important actions manually.`,
        );
      setVoice(false);
    };
    recognition.onend = () => setVoice(false);
    recognition.onerror = () => {
      setVoice(false);
      setError("Voice unavailable. Use the navigation links.");
    };
    setVoice(true);
    recognition.start();
  };
  function handleLogin(x: any) {
    if (session.current)
      post(
        "/api/v1/auth/logout",
        { refresh_token: session.current },
        token,
      ).catch(() => {});
    session.current = x.refresh_token;
    setAccount(x.name);
    setPending(true);
    setChoices([]);
    setTrip(undefined);
    setTab("overview");
    setData(undefined);
    setRecs([]);
    setToken(x.token || x.access_token);
    setRole(x.role);
    setShowAuth(false);
    refresh(x.token || x.access_token);
  }
  return (
    <div className="app">
      <aside>
        <div className="brand">
          <div className="logo">
            <Truck size={21} />
          </div>
          <span>ReturnLoad</span>
        </div>
        <nav>
          {(
            [
              ["overview", "Overview", BarChart3],
              ["operations", "Fleet operations", Building2],
              ["loads", "Return loads", PackageCheck],
              ["shipments", "Shipments", ClipboardList],
              ["bookings", "Bookings", CheckCircle2],
              ["earnings", "Earnings calculator", Calculator],
              ["reports", "Reports", FileText],
              ["forecast", "Demand & impact", Leaf],
              ["tracking", "Live tracking", Radio],
              ["admin", "Trust & health", ShieldAlert],
            ] as any[]
          ).map(([key, label, Icon], i) =>
            (key === "admin" && role !== "admin") ||
            (role === "shipper" &&
              ["operations", "loads", "tracking"].includes(key)) ? null : (
              <button
                aria-current={tab === key ? "page" : undefined}
                className={"nav " + (tab === key ? "active" : "")}
                onClick={() => {
                  setTab(key);
                  refresh(token, trip?.id);
                }}
                key={key}
              >
                <Icon size={16} />
                <span>{NAV_LABELS[lang]?.[i] || label}</span>
              </button>
            ),
          )}
        </nav>
        <div className="side-bottom">
          <div className="pill">
            {import.meta.env.VITE_DEMO === "false"
              ? "Planning estimates"
              : "Synthetic demo"}
          </div>
          {token && (
            <small>
              {account} · {role.replace("_", " ")}
            </small>
          )}
          {import.meta.env.VITE_DEMO !== "false" && (
            <label className="role-switch">
              Demo role
              <select value={role} onChange={(e) => switchRole(e.target.value)}>
                <option value="truck_owner">Truck owner</option>
                <option value="shipper">Shipper</option>
                <option value="admin">Administrator</option>
              </select>
            </label>
          )}
          {token && (
            <button className="signout" onClick={() => setShowAccount(!showAccount)}>
              Account & org
            </button>
          )}
          {token && (
            <button className="signout" onClick={signOut}>
              {t.signOut}
            </button>
          )}
          <button className="signout" onClick={() => setShowAuth(true)}>
            <LogOut size={14} /> {t.signInRegister}
          </button>
        </div>
      </aside>
      <main>
        <header>
          <div>
            <p className="eyebrow">
              {token ? role.replaceAll("_", " ").toUpperCase() : "ACCOUNT"}{" "}
              WORKSPACE
            </p>
            <h1>
              {role === "shipper" ? t.shipperTitle : t.plannerTitle}
            </h1>
            <p className="muted">
              {role === "shipper" ? t.shipperSubtitle : t.plannerSubtitle}
            </p>
          </div>
          <div className="header-actions">
            <button className="voice" onClick={startVoice}>
              <Mic size={15} />
              {voice ? t.listening : t.voice}
            </button>
            <select
              aria-label="Language"
              value={lang}
              onChange={(e) => setLang(e.target.value as Lang)}
            >
              <option value="en">English</option>
              <option value="te">తెలుగు</option>
              <option value="hi">हिन्दी</option>
            </select>
            <button
              aria-label="Refresh records"
              onClick={() => refresh(token, trip?.id)}
            >
              <RefreshCw size={16} />
            </button>
          </div>
        </header>
        {showAuth && (
          <AuthPanel onLogin={handleLogin} onClose={() => setShowAuth(false)} />
        )}
        {showAccount && token && (
          <AccountPanel
            apiBase={API}
            token={token}
            role={role}
            onClose={() => setShowAccount(false)}
          />
        )}{" "}
        {error && (
          <div role="alert" className="error">
            {error}
          </div>
        )}
        {!data ? (
          pending ? (
            <div className="loading">
              <RefreshCw className="spin" /> Loading operational data…
            </div>
          ) : null
        ) : (
          <>
            {trip && (
              <section className="hero">
                <div>
                  <p className="eyebrow trip-time">
                    RETURN TRIP ·{" "}
                    {new Date(trip.departure_at + "Z").toLocaleString()}
                  </p>
                  <h2>
                    {trip.origin} → {trip.destination}
                  </h2>
                  <label>
                    Trip{" "}
                    <select
                      aria-label="Current trip"
                      value={trip.id}
                      onChange={(e) => {
                        setRecs([]);
                        refresh(token, e.target.value);
                      }}
                    >
                      {choices.map((t) => (
                        <option key={t.id} value={t.id}>
                          {vehicleNames[t.vehicle_id] ||
                            "Trip " + t.id.slice(0, 6)}{" "}
                          ·{" "}
                          {new Date(t.departure_at + "Z").toLocaleString(
                            "en-IN",
                            {
                              day: "numeric",
                              month: "short",
                              hour: "2-digit",
                              minute: "2-digit",
                            },
                          )}
                        </option>
                      ))}
                    </select>
                  </label>{" "}
                  · {trip.max_detour_km} km max detour
                </div>
                <button onClick={() => setTab("loads")}>
                  {t.openPlanner} <Route size={17} />
                </button>
              </section>
            )}
            <section className="stats">
              <Stat
                icon={<PackageCheck />}
                label={t.availableLoads}
                value={data.available}
                tone="blue"
              />
              <Stat
                icon={<IndianRupee />}
                label={t.completedRevenue}
                value={"₹" + data.gross_revenue_inr.toLocaleString()}
                tone="green"
              />
              <Stat
                icon={<ClipboardList />}
                label={t.bookingHistory}
                value={data.bookings}
                tone="teal"
              />
              <Stat
                icon={<Truck />}
                label={t.completed}
                value={data.completed}
                tone="orange"
              />
            </section>
            {tab === "overview" && role === "shipper" && (
              <Shipments token={token} role={role} t={t} />
            )}{" "}
            {tab === "overview" && role !== "shipper" && (
              <Overview
                recs={recs}
                data={data}
                t={t}
                onLoads={() => setTab("loads")}
              />
            )}{" "}
            {tab === "operations" && (
              <Operations token={token} role={role} t={t} />
            )}{" "}
            {tab === "loads" && trip ? (
              <Loads
                key={trip.id}
                tripId={trip.id}
                recs={recs}
                token={token}
                t={t}
                weights={weights}
                setWeights={setWeights}
                applyWeights={(nextWeights) =>
                  refresh(token, trip.id, nextWeights)
                }
                refresh={() => refresh(token, trip.id)}
              />
            ) : tab === "loads" ? (
              <p>Create a trip in Fleet operations.</p>
            ) : null}{" "}
            {tab === "shipments" && (
              <Shipments token={token} role={role} t={t} />
            )}{" "}
            {tab === "bookings" && (
              <Bookings role={role} token={token} t={t} />
            )}{" "}
            {tab === "earnings" && (
              <Earnings
                calc={calc}
                setCalc={setCalc}
                result={calcResult}
                calculate={calculate}
                t={t}
              />
            )}{" "}
            {tab === "reports" && (
              <Reports token={token} trip={trip} role={role} key={trip?.id} t={t} />
            )}{" "}
            {tab === "forecast" && (
              <Forecast meta={meta} token={token} t={t} />
            )}{" "}
            {tab === "tracking" && (
              <Tracking
                key={trip?.id}
                tripId={trip?.id}
                token={token}
                t={t}
                readOnly={role === "admin" && !vehicleNames[trip?.vehicle_id]}
              />
            )}{" "}
            {tab === "admin" && (
              <Health token={token} role={role} t={t} />
            )}
          </>
        )}
      </main>
    </div>
  );
}
function Stat({
  icon,
  label,
  value,
  tone,
}: {
  icon: any;
  label: string;
  value: any;
  tone: string;
}) {
  return (
    <div className="stat">
      <div className={"stat-icon " + tone}>{icon}</div>
      <div>
        <span>{label}</span>
        <strong>{value}</strong>
      </div>
    </div>
  );
}
function Overview({
  recs,
  data,
  t,
  onLoads,
}: {
  recs: Rec[];
  data: any;
  t: Record<string, string>;
  onLoads: () => void;
}) {
  return (
    <section className="grid">
      <div className="panel">
        <div className="panel-head">
          <div>
            <p className="eyebrow">EXPLAINABLE MATCHING</p>
            <h3>{t.recommendedLoads}</h3>
          </div>
          <span className="live">ESTIMATES</span>
        </div>
        <p className="muted">Hard constraints are evaluated before ranking.</p>
        <div className="loads">
          {!recs.length && (
            <p className="empty">
              No candidates. Check the trip or post new freight.
            </p>
          )}
          {recs.slice(0, 3).map((r, i) => (
            <LoadRow r={r} i={i} key={r.shipment.id} />
          ))}
        </div>
        <button className="secondary" onClick={onLoads}>
          View all opportunities →
        </button>
      </div>
      <div className="panel impact">
        <p className="eyebrow">TRIP ECONOMICS</p>
        <h3>Contribution estimate</h3>
        <p>
          {recs[0]?.feasible ? recs[0].shipment.title : "No matching shipment"}
        </p>
        <h2>
          {recs[0]?.feasible && recs[0].expected_contribution_inr != null
            ? "₹" + recs[0].expected_contribution_inr.toLocaleString()
            : "No feasible loads"}
        </h2>
        {recs[0]?.feasible && (
          <dl className="estimate">
            <dt>Freight payment</dt>
            <dd>₹{recs[0].shipment.price_inr.toLocaleString("en-IN")}</dd>
            <dt>Extra travel cost</dt>
            <dd>₹{recs[0].estimated_expense_inr}</dd>
            <dt>Extra distance</dt>
            <dd>{recs[0].detour_km} km</dd>
            <dt>Free capacity</dt>
            <dd>{recs[0].remaining_tonnes?.toFixed(1)} t</dd>
          </dl>
        )}
        <p className="muted">
          Estimated benefit for the top-ranked load. Compare combinations in
          Reports.
        </p>
      </div>
    </section>
  );
}
function Loads({
  recs,
  tripId,
  token,
  t,
  weights,
  setWeights,
  applyWeights,
  refresh,
}: {
  recs: Rec[];
  tripId: string;
  token: string;
  t: Record<string, string>;
  weights: { route_weight: number; profit_weight: number };
  setWeights: (w: { route_weight: number; profit_weight: number }) => void;
  applyWeights: (w: { route_weight: number; profit_weight: number }) => void;
  refresh: () => void;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  const [route, setRoute] = useState<any>();
  const [fleetPlan, setFleetPlan] = useState<any>();
  const [msg, setMsg] = useState("");
  const [q, search] = useState("");
  const [sort, order] = useState(false);
  const [feasibilityFilter, setFeasibilityFilter] = useState<"all" | "feasible" | "rejected">("all");
  const [cargoFilter, setCargoFilter] = useState("all");
  const [page, setPage] = useState(0);
  const pageSize = 8;
  const toggle = (r: Rec) => {
    setRoute(null);
    setSelected((x) =>
      x.includes(r.shipment.id)
        ? x.filter((id) => id !== r.shipment.id)
        : [...x, r.shipment.id],
    );
  };
  const plan = () =>
    post(
      "/api/v1/routing/plan",
      { trip_id: tripId, shipment_ids: selected },
      token,
    )
      .then(setRoute)
      .catch((e) => setMsg(e.message));
  const solveFleet = () =>
    post("/api/v1/optimization/fleet", { trip_ids: [] }, token)
      .then(setFleetPlan)
      .catch((e) => setMsg(e.message));
  const requestKeys = useRef(new Map<string, string>());
  const book = async () => {
    if (!tripId || !selected.length) {
      setMsg("Select at least one feasible shipment.");
      return;
    }
    if (!confirm("Request the selected bookings?")) return;
    try {
      for (const id of selected) {
        if (!requestKeys.current.has(id))
          requestKeys.current.set(id, crypto.randomUUID());
        await post(
          "/api/v1/bookings",
          { trip_id: tripId, shipment_id: id },
          token,
          { "Idempotency-Key": requestKeys.current.get(id)! },
        );
        requestKeys.current.delete(id);
      }
      setMsg("Booking requests created. Review them in Bookings.");
    } catch (e: any) {
      setMsg("Check Bookings for partial success. " + e.message);
    } finally {
      setSelected([]);
      setRoute(null);
      refresh();
    }
  };
  const utilWeight = Math.max(0, Number((1 - weights.route_weight - weights.profit_weight).toFixed(2)));
  const filtered = recs
    .filter((r) => r.shipment.title.toLowerCase().includes(q.toLowerCase()))
    .filter((r) =>
      feasibilityFilter === "all"
        ? true
        : feasibilityFilter === "feasible"
          ? r.feasible
          : !r.feasible,
    )
    .filter((r) =>
      cargoFilter === "all" ? true : r.shipment.cargo_type === cargoFilter,
    )
    .sort((a, b) =>
      sort ? b.shipment.price_inr - a.shipment.price_inr : 0,
    );
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const visible = filtered.slice(page * pageSize, (page + 1) * pageSize);
  return (
    <section className="panel wide">
      <div className="panel-head">
        <div>
          <p className="eyebrow">CONSTRAINT-AWARE OPPORTUNITIES</p>
          <h3>{t.allRecommended}</h3>
          {!recs.length && <p>No candidates for this trip.</p>}
        </div>
        <span className="live">
          {recs.filter((x) => x.feasible).length} FEASIBLE
        </span>
      </div>
      <p className="muted">
        Select compatible loads, plan the pickup/delivery sequence, then submit
        idempotent booking requests. Hard constraints are never overridden by weights.
      </p>
      <div className="weights-bar">
        <label>
          Route fit ({Math.round(weights.route_weight * 100)}%)
          <input
            type="range"
            min="0"
            max="1"
            step="0.05"
            value={weights.route_weight}
            onChange={(e) => {
              const rw = Number(e.target.value);
              const pw = Math.min(weights.profit_weight, Number((1 - rw).toFixed(2)));
              setWeights({ route_weight: rw, profit_weight: pw });
            }}
          />
        </label>
        <label>
          Contribution ({Math.round(weights.profit_weight * 100)}%)
          <input
            type="range"
            min="0"
            max="1"
            step="0.05"
            value={weights.profit_weight}
            onChange={(e) => {
              const pw = Number(e.target.value);
              const rw = Math.min(weights.route_weight, Number((1 - pw).toFixed(2)));
              setWeights({ route_weight: rw, profit_weight: pw });
            }}
          />
        </label>
        <span className="muted">Utilization weight: {Math.round(utilWeight * 100)}%</span>
        <button className="mini" onClick={() => applyWeights(weights)}>
          Apply weights
        </button>
      </div>
      <div className="freight-filter">
        <label>
          Find freight{" "}
          <input
            type="search"
            value={q}
            onChange={(e) => {
              search(e.target.value);
              setPage(0);
            }}
          />
        </label>
        <label>
          Status{" "}
          <select
            value={feasibilityFilter}
            onChange={(e) => {
              setFeasibilityFilter(e.target.value as any);
              setPage(0);
            }}
          >
            <option value="all">All</option>
            <option value="feasible">Feasible only</option>
            <option value="rejected">Rejected only</option>
          </select>
        </label>
        <label>
          Cargo{" "}
          <select
            value={cargoFilter}
            onChange={(e) => {
              setCargoFilter(e.target.value);
              setPage(0);
            }}
          >
            <option value="all">All cargo</option>
            <option value="general">general</option>
            <option value="cold_chain">cold_chain</option>
            <option value="textiles">textiles</option>
            <option value="packaged_food">packaged_food</option>
            <option value="machinery">machinery</option>
          </select>
        </label>
        <button onClick={() => order(!sort)}>
          Sort by {sort ? "score" : "payment"}
        </button>
      </div>
      {visible.map((r, i) => (
        <LoadRow
          r={r}
          i={page * pageSize + i}
          key={r.shipment.id}
          onSelect={toggle}
          selected={selected.includes(r.shipment.id)}
        />
      ))}
      {!visible.length && recs.length > 0 && (
        <div className="empty">No loads match the current filters.</div>
      )}
      {totalPages > 1 && (
        <div className="action-row">
          <button className="mini" disabled={page === 0} onClick={() => setPage(page - 1)}>
            Previous
          </button>
          <span className="muted">
            Page {page + 1} of {totalPages}
          </span>
          <button
            className="mini"
            disabled={page + 1 >= totalPages}
            onClick={() => setPage(page + 1)}
          >
            Next
          </button>
        </div>
      )}
      <div className="action-row">
        <button disabled={!selected.length || !tripId} onClick={plan}>
          <Route size={16} /> {t.planRoute}
        </button>
        <button disabled={!selected.length || !tripId} onClick={book}>
          <CheckCircle2 size={16} /> {t.requestBooking}
        </button>
        <button className="secondary" onClick={solveFleet}>
          <Truck size={16} /> {t.fleetOptimize}
        </button>
      </div>
      {route && (
        <div className="route-result">
          <b>{route.status}</b> · {route.provider} ·{" "}
          {route.distance_km == null
            ? ""
            : route.distance_km.toFixed(1) + " km · "}{" "}
          {route.stops?.length || 0} stops
          <p>{route.warning}</p>
          {route.attribution && <p>{route.attribution}</p>}
          {route.limitations && <p>{route.limitations}</p>}
          {route.reason || (
            <>
              <Itinerary route={route} titles={route.shipment_titles || {}} />
              <RouteMap route={route} />
            </>
          )}
        </div>
      )}
      {fleetPlan && (
        <div className="route-result">
          <b>Fleet optimization ({fleetPlan.status})</b> · optimality:{" "}
          {fleetPlan.optimality} · ₹{fleetPlan.contribution.toLocaleString()} incremental
          benefit · {fleetPlan.shipment_ids.length} assigned /{" "}
          {fleetPlan.unassigned_shipment_ids.length} unassigned
          <p>{fleetPlan.warning}</p>
          {fleetPlan.routes.map((r: any) => (
            <details className="trip-details" open key={r.trip_id}>
              <summary>
                Trip {r.trip_id.slice(0, 6)} · {r.stops.length} stops · ₹{r.benefit.toLocaleString()}
              </summary>
              <Itinerary route={r} titles={fleetPlan.shipment_titles || {}} />
            </details>
          ))}
          {fleetPlan.unassigned_shipment_ids.length > 0 && (
            <div className="unassigned-list">
              <b>Unassigned explanations:</b>
              {fleetPlan.unassigned_shipment_ids.map((uid: string) => (
                <p key={uid}>
                  {fleetPlan.shipment_titles?.[uid] || uid}:{" "}
                  {fleetPlan.unassigned_reasons?.[uid] || "Unassigned"}
                </p>
              ))}
            </div>
          )}
        </div>
      )}
      {msg && <div className="workflow-message">{msg}</div>}
      <div className="callout">
        <IndianRupee size={18} />
        <span>
          <b>Optimization preview:</b> selected gross ₹
          {recs
            .filter((r) => selected.includes(r.shipment.id))
            .reduce((a, r) => a + r.shipment.price_inr, 0)
            .toLocaleString()}
          . Plan to verify combined feasibility.
        </span>
      </div>
    </section>
  );
}
function Earnings({
  calc,
  setCalc,
  result,
  calculate,
  t,
}: {
  calc: any;
  setCalc: (x: any) => void;
  result: any;
  calculate: () => void;
  t: Record<string, string>;
}) {
  return (
    <section className="panel wide">
      <p className="eyebrow">TRANSPARENT FINANCIAL MODEL</p>
      <h3>{t.calculatorTitle}</h3>
      <div className="form-grid">
        {[
          ["distance_km", "Loaded distance (km)"],
          ["empty_distance_km", "Empty baseline distance (km)"],
          ["revenue", "Freight revenue (₹)"],
          ["mileage_loaded", "Loaded mileage (km/l)"],
          ["diesel_price", "Diesel price (₹/l)"],
        ].map(([key, label]) => (
          <label key={key}>
            {label}
            <input
              type="number"
              value={calc[key]}
              onChange={(e) =>
                setCalc({ ...calc, [key]: Number(e.target.value) })
              }
            />
          </label>
        ))}
      </div>
      <button onClick={calculate}>
        Calculate contribution <Calculator size={16} />
      </button>
      {result && (
        <div className="result-grid">
          <Result
            label="Variable expenses"
            value={"₹" + result.variable_expenses.toLocaleString()}
          />
          <Result
            label="Contribution"
            value={"₹" + result.contribution.toLocaleString()}
          />
          <Result
            label="Incremental benefit"
            value={"₹" + result.incremental_benefit.toLocaleString()}
          />
        </div>
      )}
    </section>
  );
}
function Result({ label, value }: { label: string; value: string }) {
  return (
    <div className="result">
      <span>{label}</span>
      <b>{value}</b>
    </div>
  );
}
function Forecast({
  meta,
  token,
  t,
}: {
  meta: any;
  token: string;
  t: Record<string, string>;
}) {
  const [city, setCity] = useState("Hyderabad");
  const [model, setModel] = useState("historical_average");
  const [daysAhead, setDaysAhead] = useState(1);
  const [prediction, setPrediction] = useState<any>();
  const [err, setErr] = useState("");
  const runPredict = () => {
    setErr("");
    post(
      "/api/v1/forecast/predict",
      { city, model, days_ahead: daysAhead },
      token,
    )
      .then(setPrediction)
      .catch((e) => setErr(e.message));
  };
  return (
    <section className="panel wide">
      <p className="eyebrow">AI/ML MODEL MANAGEMENT</p>
      <h3>{t.forecastTitle}</h3>
      <p className="muted">
        Later dates form the evaluation set.{" "}
        {meta?.available
          ? meta.synthetic
            ? "Synthetic training data."
            : "Imported records, unverified."
          : "Evaluation unavailable."}
      </p>
      {meta?.available ? (
        <div className="result-grid">
          {Object.entries(meta.metrics).map(([k, v]: any) => (
            <Result
              key={k}
              label={k.replace("_", " ")}
              value={`MAE ${v.mae.toFixed(3)} · RMSE ${v.rmse.toFixed(3)}`}
            />
          ))}
        </div>
      ) : (
        <div className="empty">
          Train the model artifact to view evaluation metrics.
        </div>
      )}
      <div className="form-grid">
        <label>
          Pickup city
          <select value={city} onChange={(e) => setCity(e.target.value)}>
            {Object.keys(cities).map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Model
          <select value={model} onChange={(e) => setModel(e.target.value)}>
            <option value="historical_average">historical_average (operational baseline)</option>
            <option value="random_forest">random_forest (synthetic artifact)</option>
            <option value="xgboost">xgboost (synthetic artifact)</option>
          </select>
        </label>
        <label>
          Days ahead
          <input
            type="number"
            min={1}
            max={30}
            value={daysAhead}
            onChange={(e) => setDaysAhead(Number(e.target.value))}
          />
        </label>
      </div>
      <button onClick={runPredict}>Run demand prediction</button>
      {err && <div className="error">{err}</div>}
      {prediction && (
        <div className="route-result">
          {prediction.available === false ? (
            <b>Artifact unavailable: {prediction.reason}</b>
          ) : (
            <>
              <b>
                {prediction.city} · {prediction.model} · predicted daily shipments:{" "}
                {prediction.prediction}
              </b>
              <p>
                Provenance: {prediction.data_type}
                {prediction.version ? ` · version ${prediction.version}` : ""}
                {prediction.target_date ? ` · target date ${prediction.target_date}` : ""}
                {prediction.uncertainty ? ` · ${prediction.uncertainty}` : ""}
              </p>
            </>
          )}
        </div>
      )}
      <div className="callout">
        <BarChart3 size={18} />
        <span>
          Model accuracy on synthetic data does not prove accuracy on real
          freight demand. Core dispatch optimization works independently of ML availability.
        </span>
      </div>
    </section>
  );
}
function Operations({
  token,
  role,
  t,
}: {
  token: string;
  role: string;
  t: Record<string, string>;
}) {
  const [vehicles, setVehicles] = useState<any[]>([]);
  const [trips, setTrips] = useState<any[]>([]);
  const [drivers, setDrivers] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  const [driver, setDriver] = useState({
    name: "",
    license_number: "",
    phone: "",
    max_shift_hours: 11,
  });
  const [vehicle, setVehicle] = useState<any>({
    name: "",
    vehicle_type: "container_truck",
    capacity_tonnes: 10,
    capacity_m3: 35,
    mileage_kmpl: 4,
    operating_cost_per_km: 2.2,
    length_m: 7.5,
    width_m: 2.4,
    height_m: 2.5,
    gross_weight_limit_tonnes: 16.2,
    axle_count: 2,
  });
  const [trip, setTrip] = useState<any>({
    vehicle_id: "",
    driver_id: "",
    origin: "Vijayawada",
    destination: "Hyderabad",
    origin_lat: 16.5062,
    origin_lon: 80.648,
    destination_lat: 17.385,
    destination_lon: 78.4867,
    departure_at: new Date(
      Date.now() + 86400000 - new Date().getTimezoneOffset() * 60000,
    )
      .toISOString()
      .slice(0, 16),
    max_detour_km: 120,
    max_route_hours: 24,
  });
  const load = () =>
    Promise.all([
      get("/api/v1/vehicles", token),
      get("/api/v1/trips", token),
      get("/api/v1/drivers", token),
    ])
      .then(([v, t, d]) => {
        setVehicles(v);
        setTrips(t);
        setDrivers(d);
        if (!trip.vehicle_id && v[0])
          setTrip((x: any) => ({ ...x, vehicle_id: v[0].id }));
      })
      .catch(() => setMsg("Unable to load fleet records."));
  useEffect(() => {
    load();
  }, [token]);
  const addDriver = () =>
    post("/api/v1/drivers", driver, token)
      .then(() => {
        setDriver({ name: "", license_number: "", phone: "", max_shift_hours: 11 });
        setMsg("Driver registered.");
        load();
      })
      .catch((e) => setMsg(e.message));
  const addVehicle = () =>
    post("/api/v1/vehicles", vehicle, token)
      .then(() => {
        setMsg("Vehicle registered.");
        load();
      })
      .catch((e) => setMsg(e.message));
  const addTrip = () =>
    post(
      "/api/v1/trips",
      {
        ...trip,
        driver_id: trip.driver_id || null,
        departure_at: trip.departure_at
          ? new Date(trip.departure_at).toISOString()
          : null,
      },
      token,
    )
      .then(() => {
        setMsg("Return trip created.");
        load();
      })
      .catch((e) => setMsg(e.message));
  return (
    <section className="workflow-grid">
      <div className="panel">
        <p className="eyebrow">FLEET & VEHICLES</p>
        <h3>{t.registerVehicle}</h3>
        <div className="form-grid one">
          <label>
            Mileage (km/l)
            <input
              type="number"
              value={vehicle.mileage_kmpl}
              onChange={(e) =>
                setVehicle({ ...vehicle, mileage_kmpl: Number(e.target.value) })
              }
            />
          </label>
          <label>
            Non-fuel cost (₹/km)
            <input
              type="number"
              value={vehicle.operating_cost_per_km}
              onChange={(e) =>
                setVehicle({
                  ...vehicle,
                  operating_cost_per_km: Number(e.target.value),
                })
              }
            />
          </label>
          <label>
            Vehicle name
            <input
              value={vehicle.name}
              onChange={(e) => setVehicle({ ...vehicle, name: e.target.value })}
              placeholder="RL-AP-02"
            />
          </label>
          <label>
            Type
            <select
              value={vehicle.vehicle_type}
              onChange={(e) =>
                setVehicle({ ...vehicle, vehicle_type: e.target.value })
              }
            >
              <option>container_truck</option>
              <option>flatbed</option>
              <option>refrigerated</option>
            </select>
          </label>
          <label>
            Capacity (tonnes)
            <input
              type="number"
              value={vehicle.capacity_tonnes}
              onChange={(e) =>
                setVehicle({
                  ...vehicle,
                  capacity_tonnes: Number(e.target.value),
                })
              }
            />
          </label>
          <label>
            Capacity (m³)
            <input
              type="number"
              value={vehicle.capacity_m3}
              onChange={(e) =>
                setVehicle({ ...vehicle, capacity_m3: Number(e.target.value) })
              }
            />
          </label>
          <label>
            Length (m)
            <input
              type="number"
              step="0.1"
              value={vehicle.length_m ?? ""}
              onChange={(e) =>
                setVehicle({
                  ...vehicle,
                  length_m: e.target.value ? Number(e.target.value) : undefined,
                })
              }
            />
          </label>
          <label>
            Width × Height (m)
            <div className="inline-pair">
              <input
                type="number"
                step="0.1"
                aria-label="Vehicle width"
                value={vehicle.width_m ?? ""}
                onChange={(e) =>
                  setVehicle({
                    ...vehicle,
                    width_m: e.target.value ? Number(e.target.value) : undefined,
                  })
                }
              />
              <input
                type="number"
                step="0.1"
                aria-label="Vehicle height"
                value={vehicle.height_m ?? ""}
                onChange={(e) =>
                  setVehicle({
                    ...vehicle,
                    height_m: e.target.value ? Number(e.target.value) : undefined,
                  })
                }
              />
            </div>
          </label>
        </div>
        <button onClick={addVehicle}>
          <Plus size={15} /> Register vehicle
        </button>
        {vehicles.map((v) => (
          <div className="record" key={v.id}>
            <Truck size={15} />
            <span>
              <b>{v.name}</b>
              <small>
                {v.vehicle_type} · {v.capacity_tonnes} t · {v.capacity_m3} m³
              </small>
            </span>
            <CheckCircle2 size={15} />
          </div>
        ))}
      </div>
      <div className="panel">
        <p className="eyebrow">TRIP MANAGEMENT</p>
        <h3>{t.createTrip}</h3>
        <div className="form-grid one">
          <label>
            Vehicle
            <select
              value={trip.vehicle_id}
              onChange={(e) => setTrip({ ...trip, vehicle_id: e.target.value })}
            >
              {vehicles.map((v) => (
                <option value={v.id} key={v.id}>
                  {v.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Driver (optional)
            <select
              value={trip.driver_id}
              onChange={(e) => setTrip({ ...trip, driver_id: e.target.value })}
            >
              <option value="">Unassigned / self-driven</option>
              {drivers.map((d) => (
                <option value={d.id} key={d.id}>
                  {d.name} ({d.max_shift_hours} h HOS)
                </option>
              ))}
            </select>
          </label>
          <label>Origin{cityInput(trip, setTrip, "origin", "origin")}</label>
          <label>
            Destination{cityInput(trip, setTrip, "destination", "destination")}
          </label>
          <label>
            Departure
            <input
              type="datetime-local"
              value={trip.departure_at}
              onChange={(e) =>
                setTrip({ ...trip, departure_at: e.target.value })
              }
            />
          </label>
          <label>
            Max detour (km)
            <input
              type="number"
              value={trip.max_detour_km}
              onChange={(e) =>
                setTrip({ ...trip, max_detour_km: Number(e.target.value) })
              }
            />
          </label>
          <label>
            Max route hours
            <input
              type="number"
              min={1}
              max={168}
              value={trip.max_route_hours}
              onChange={(e) =>
                setTrip({ ...trip, max_route_hours: Number(e.target.value) })
              }
            />
          </label>
        </div>
        <button disabled={!trip.vehicle_id} onClick={addTrip}>
          <Route size={15} /> Create trip
        </button>
        {trips.map((t) => (
          <div className="record" key={t.id}>
            <MapPin size={15} />
            <span>
              <b>
                {t.origin} → {t.destination}
              </b>
              <small>
                {new Date(t.departure_at + "Z").toLocaleString()} ·{" "}
                {t.max_detour_km} km detour · {t.max_route_hours} h limit
              </small>
            </span>
            <Clock size={15} />
          </div>
        ))}
      </div>
      {msg && <div className="workflow-message">{msg}</div>}
      <div className="panel wide">
        <p className="eyebrow">DRIVER COMPLIANCE</p>
        <h3>Register driver</h3>
        <div className="form-grid">
          <label>
            Driver name
            <input
              value={driver.name}
              onChange={(e) => setDriver({ ...driver, name: e.target.value })}
              placeholder="Ramesh Kumar"
            />
          </label>
          <label>
            License number
            <input
              value={driver.license_number}
              onChange={(e) =>
                setDriver({ ...driver, license_number: e.target.value })
              }
              placeholder="AP16-2020-0014521"
            />
          </label>
          <label>
            Phone
            <input
              value={driver.phone}
              onChange={(e) => setDriver({ ...driver, phone: e.target.value })}
              placeholder="+91-9000000000"
            />
          </label>
          <label>
            Max shift hours
            <input
              type="number"
              min={1}
              max={24}
              value={driver.max_shift_hours}
              onChange={(e) =>
                setDriver({
                  ...driver,
                  max_shift_hours: Number(e.target.value),
                })
              }
            />
          </label>
        </div>
        <button onClick={addDriver}>
          <Plus size={15} /> Register driver
        </button>
        {drivers.map((d) => (
          <div className="record" key={d.id}>
            <Truck size={15} />
            <span>
              <b>{d.name}</b>
              <small>
                License {d.license_number} · max {d.max_shift_hours} h/shift{" "}
                {d.phone ? `· ${d.phone}` : ""}
              </small>
            </span>
            <span className="status-dot">{d.active ? "active" : "inactive"}</span>
          </div>
        ))}
      </div>
      <DocumentsPanel
        apiBase={API}
        token={token}
        role={role}
        title={t.documentsTitle}
      />
    </section>
  );
}
function localTime(value: string) {
  const d = new Date(value);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}
function Shipments({
  token,
  role,
  t,
}: {
  token: string;
  role: string;
  t: Record<string, string>;
}) {
  const [rows, setRows] = useState<any[]>([]);
  const [statusFilter, setStatusFilter] = useState("available");
  const [query, setQuery] = useState("");
  const [priceEstimate, setPriceEstimate] = useState<any>();
  const [msg, setMsg] = useState("");
  const [form, setForm] = useState<any>({
    title: "",
    cargo_type: "general",
    weight_tonnes: 1,
    volume_m3: 2,
    pickup_city: "Vijayawada",
    delivery_city: "Hyderabad",
    pickup_lat: 16.5062,
    pickup_lon: 80.648,
    delivery_lat: 17.385,
    delivery_lon: 78.4867,
    pickup_by: new Date(Date.now() + 2 * 86400000).toISOString(),
    deliver_by: new Date(Date.now() + 3 * 86400000).toISOString(),
    price_inr: 2500,
    service_minutes: 30,
    compatible_vehicle_types: [],
  });
  const load = (sf = statusFilter) =>
    get(`/api/v1/shipments?status_filter=${sf}`, token)
      .then(setRows)
      .catch(() => setMsg("Unable to load shipment records."));
  useEffect(() => {
    load(statusFilter);
  }, [token, statusFilter]);
  const create = () =>
    post("/api/v1/shipments", form, token)
      .then(() => {
        setMsg("Shipment posted.");
        load(statusFilter);
      })
      .catch((e) => setMsg(e.message));
  const estimatePrice = () => {
    const km = Math.max(
      20,
      Math.round(
        Math.hypot(
          (form.delivery_lat - form.pickup_lat) * 111,
          (form.delivery_lon - form.pickup_lon) * 105,
        ) * 1.18,
      ),
    );
    post("/api/v1/pricing/estimate", {
      distance_km: km,
      weight_tonnes: form.weight_tonnes,
      volume_m3: form.volume_m3,
      vehicle_type: form.compatible_vehicle_types[0] || "container_truck",
    })
      .then((res) => {
        setPriceEstimate(res);
        setForm({ ...form, price_inr: res.reasonable_inr });
      })
      .catch((e) => setMsg(e.message));
  };
  const visibleRows = rows.filter((r) =>
    r.title.toLowerCase().includes(query.toLowerCase()),
  );
  return (
    <section className="workflow-grid">
      <div className="panel">
        <p className="eyebrow">SHIPPER WORKFLOW</p>
        <h3>{t.postShipment}</h3>
        <div className="form-grid one">
          <label>
            Shipment title
            <input
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="Industrial parts"
            />
          </label>
          <label>
            Cargo type
            <select
              value={form.cargo_type}
              onChange={(e) => setForm({ ...form, cargo_type: e.target.value })}
            >
              <option>general</option>
              <option>cold_chain</option>
              <option>textiles</option>
              <option>packaged_food</option>
              <option>machinery</option>
            </select>
          </label>
          <label>
            Weight (tonnes)
            <input
              type="number"
              value={form.weight_tonnes}
              onChange={(e) =>
                setForm({ ...form, weight_tonnes: Number(e.target.value) })
              }
            />
          </label>
          <label>
            Volume (m³)
            <input
              type="number"
              value={form.volume_m3}
              onChange={(e) =>
                setForm({ ...form, volume_m3: Number(e.target.value) })
              }
            />
          </label>
          <label>
            Pickup city{cityInput(form, setForm, "pickup_city", "pickup")}
          </label>
          <label>
            Delivery city{cityInput(form, setForm, "delivery_city", "delivery")}
          </label>
          <label>
            Pickup deadline
            <input
              type="datetime-local"
              value={localTime(form.pickup_by)}
              onChange={(e) => {
                if (e.target.value)
                  setForm({
                    ...form,
                    pickup_by: new Date(e.target.value).toISOString(),
                  });
              }}
            />
          </label>
          <label>
            Delivery deadline
            <input
              type="datetime-local"
              value={localTime(form.deliver_by)}
              onChange={(e) => {
                if (e.target.value)
                  setForm({
                    ...form,
                    deliver_by: new Date(e.target.value).toISOString(),
                  });
              }}
            />
          </label>
          <label>
            Allowed vehicle types (comma-separated, optional)
            <input
              placeholder="container_truck,refrigerated"
              value={form.compatible_vehicle_types.join(",")}
              onChange={(e) =>
                setForm({
                  ...form,
                  compatible_vehicle_types: e.target.value
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                })
              }
            />
          </label>
          <label>
            Freight payment (₹)
            <input
              type="number"
              value={form.price_inr}
              onChange={(e) =>
                setForm({ ...form, price_inr: Number(e.target.value) })
              }
            />
          </label>
          <label>
            Stop loading/unloading time (min)
            <input
              type="number"
              min={0}
              max={480}
              value={form.service_minutes}
              onChange={(e) =>
                setForm({ ...form, service_minutes: Number(e.target.value) })
              }
            />
          </label>
        </div>
        <div className="action-row">
          <button
            disabled={role !== "shipper" && role !== "admin"}
            onClick={create}
          >
            <Plus size={15} /> Post shipment
          </button>
          <button type="button" className="secondary" onClick={estimatePrice}>
            <Calculator size={15} /> Estimate suggested price
          </button>
        </div>
        {priceEstimate && (
          <p className="muted">
            Suggested range ₹{priceEstimate.range_inr.low.toLocaleString()} – ₹
            {priceEstimate.range_inr.high.toLocaleString()} ({priceEstimate.method},
            unverified market baseline).
          </p>
        )}
        {role !== "shipper" && (
          <p className="muted">
            Switch to the shipper account to publish freight.
          </p>
        )}
        {msg && <div className="workflow-message">{msg}</div>}
      </div>
      <div className="panel">
        <p className="eyebrow">MARKETPLACE INVENTORY</p>
        <h3>{t.availableShipments}</h3>
        <div className="freight-filter">
          <label>
            Search{" "}
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <label>
            Status{" "}
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="available">available</option>
              <option value="reserved">reserved</option>
              <option value="completed">completed</option>
              <option value="cancelled">cancelled</option>
            </select>
          </label>
        </div>
        {visibleRows.map((r) => (
          <div className="record" key={r.id}>
            <PackageCheck size={15} />
            <span>
              <b>{r.title}</b>
              <small>
                {r.pickup_city} → {r.delivery_city} · {r.weight_tonnes} t · ₹
                {r.price_inr.toLocaleString()} · {r.cargo_type}
              </small>
            </span>
            <span className="status-dot">{r.status}</span>
          </div>
        ))}
        {!visibleRows.length && (
          <div className="empty">
            No shipments currently match this status or search.
          </div>
        )}
      </div>
      <DocumentsPanel
        apiBase={API}
        token={token}
        role={role}
        title={t.documentsTitle}
      />
    </section>
  );
}
function AdvanceBooking({
  state,
  role,
  advance,
}: {
  state: string;
  role: string;
  advance: (event: string) => void;
}) {
  const action = bookingAction(state, role);
  if (!action) return null;
  return (
    <button className="mini" onClick={() => advance(action)}>
      {action === "accepted" ? "Accept" : action.replaceAll("_", " ")}
    </button>
  );
}
function Bookings({
  token,
  role,
  t,
}: {
  token: string;
  role: string;
  t: Record<string, string>;
}) {
  const [rows, setRows] = useState<any[]>([]);
  const [notes, setNotes] = useState<any[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [preview, setPreview] = useState<any>();
  const [tracking, viewTracking] = useState("");
  const [msg, setMsg] = useState("");
  const load = () =>
    Promise.all([
      get("/api/v1/bookings", token),
      get("/api/v1/notifications", token),
    ])
      .then(([b, n]) => {
        setRows(b);
        setNotes(n);
      })
      .catch(() => setMsg("Unable to load bookings or notifications."));
  useEffect(() => {
    load();
  }, [token]);
  const change = (id: string, status: string) =>
    patch(`/api/v1/bookings/${id}/status`, { status }, token)
      .then(load)
      .catch((e) => setMsg(e.message));
  const issueInvoice = (bookingId: string) =>
    post("/api/v1/invoices", { booking_id: bookingId }, token)
      .then((inv) => setMsg(`GST invoice ${inv.invoice_number} issued (₹${inv.total_payable_inr}).`))
      .catch((e) => setMsg(e.message));
  const filteredRows = rows.filter(
    (r) => statusFilter === "all" || r.status === statusFilter,
  );
  return (
    <section className="workflow-grid">
      <div className="panel">
        <p className="eyebrow">BOOKING LIFECYCLE</p>
        <h3>{t.bookingsTitle}</h3>
        <div className="freight-filter">
          <label>
            Filter status{" "}
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="all">All statuses</option>
              <option value="requested">requested</option>
              <option value="accepted">accepted</option>
              <option value="confirmed">confirmed</option>
              <option value="in_transit">in_transit</option>
              <option value="delivered">delivered</option>
              <option value="completed">completed</option>
              <option value="cancelled">cancelled</option>
              <option value="expired">expired</option>
            </select>
          </label>
        </div>
        {filteredRows.map((r) => (
          <div className="record" key={r.id}>
            <CheckCircle2 size={15} />
            <span>
              <b>{r.shipment_title}</b>
              <small>
                {r.origin} → {r.destination} · ₹{r.price_inr.toLocaleString()} ·{" "}
                {r.status}{" "}
                {r.reservation_expires_at &&
                  " · expires " +
                    new Date(r.reservation_expires_at).toLocaleTimeString()}
              </small>
            </span>
            {role === "shipper" &&
              [
                "confirmed",
                "pickup_pending",
                "cargo_picked_up",
                "in_transit",
              ].includes(r.status) && (
                <button
                  className="mini"
                  onClick={() =>
                    viewTracking(tracking === r.trip_id ? "" : r.trip_id)
                  }
                >
                  {tracking === r.trip_id ? "Close history" : "Track trip"}
                </button>
              )}
            <AdvanceBooking
              state={r.status}
              role={role}
              advance={(next) => change(r.id, next)}
            />
            {["truck_owner", "fleet_manager", "admin"].includes(role) &&
              ["delivered", "completed"].includes(r.status) && (
                <button
                  className="mini"
                  onClick={() => issueInvoice(r.id)}
                >
                  Issue GST invoice
                </button>
              )}
            {["requested", "accepted", "confirmed", "pickup_pending"].includes(
              r.status,
            ) && (
              <button
                className="mini danger"
                onClick={() =>
                  confirm("Cancel booking?") && change(r.id, "cancelled")
                }
              >
                Cancel
              </button>
            )}
          </div>
        ))}
        {!filteredRows.length && (
          <div className="empty">
            No bookings match this filter. Select a feasible return load to create one.
          </div>
        )}
      </div>
      <div className="panel">
        <p className="eyebrow">IN-APP NOTIFICATIONS</p>
        <h3>{t.notificationsTitle}</h3>
        {preview && (
          <div className="callout">
            <div>
              <b>Local email preview · no email sent</b>
              <p>{preview.subject}</p>
              <p>{preview.message}</p>
            </div>
            <button className="mini" onClick={() => setPreview(null)}>
              Close
            </button>
          </div>
        )}
        {notes.slice(0, 8).map((n) => (
          <div className="record" key={n.id}>
            <Bell size={15} />
            <span>
              <b>{n.title}</b>
              <small>{n.message}</small>
            </span>
            <button
              className="mini"
              onClick={() =>
                post("/api/v1/notifications/" + n.id + "/email", {}, token)
                  .then(setPreview)
                  .catch((e) => setMsg(e.message))
              }
            >
              Preview email
            </button>
            {!n.read && (
              <button
                className="mini"
                onClick={() =>
                  patch(`/api/v1/notifications/${n.id}/read`, {}, token)
                    .then(load)
                    .catch((e) => setMsg(e.message))
                }
              >
                Mark read
              </button>
            )}
          </div>
        ))}
        {!notes.length && (
          <div className="empty">
            Notifications will appear when booking activity occurs.
          </div>
        )}
      </div>
      {tracking && (
        <Tracking key={tracking} token={token} tripId={tracking} readOnly />
      )}
      {msg && <div className="workflow-message">{msg}</div>}
    </section>
  );
}
function Tracking({ token, tripId, t, readOnly = false }: any) {
  const [events, setEvents] = useState<any[]>([]),
    [msg, setMsg] = useState(""),
    [active, setActive] = useState(readOnly),
    [watching, setWatching] = useState(false);
  const watchRef = useRef<number | null>(null);
  const lastWatchSent = useRef(0);
  useEffect(() => {
    if (!tripId) return;
    let disposed = false,
      ws: WebSocket,
      timer: number;
    function connect() {
      ws = new WebSocket(wsBase() + "/ws/tracking/" + tripId);
      ws.onopen = () => ws.send(token);
      ws.onmessage = (e) => {
        if (!disposed) {
          const payload = JSON.parse(e.data);
          if (payload.events) setEvents(payload.events);
          setMsg("Connected");
        }
      };
      ws.onclose = (e) => {
        if (disposed) return;
        setEvents([]);
        if (e.code === 1008) {
          setActive(false);
          setMsg("Sharing inactive or access unavailable.");
          return;
        }
        setMsg("Reconnecting…");
        timer = window.setTimeout(connect, 3000);
      };
    }
    if (active) connect();
    return () => {
      disposed = true;
      clearTimeout(timer);
      ws?.close();
    };
  }, [active, tripId, token]);
  useEffect(() => {
    return () => {
      if (watchRef.current !== null && navigator.geolocation) {
        navigator.geolocation.clearWatch(watchRef.current);
      }
    };
  }, []);
  if (!tripId) return <p>Create a trip to share a location.</p>;
  const consent = async (value: boolean) => {
    if (
      !confirm(
        value
          ? "Share this trip’s location with administrators and confirmed shippers?"
          : "Revoke access and delete this trip’s history?",
      )
    )
      return;
    try {
      await post(
        "/api/v1/tracking/" + tripId + "/consent",
        { active: value },
        token,
      );
      if (!value && watchRef.current !== null && navigator.geolocation) {
        navigator.geolocation.clearWatch(watchRef.current);
        watchRef.current = null;
        setWatching(false);
      }
      setActive(value);
      setEvents([]);
      setMsg(value ? "Connecting…" : "Revoked");
    } catch {
      setMsg("Only the trip owner can change sharing.");
    }
  };
  const send = (latitude: number, longitude: number, simulated: boolean) =>
    post(
      "/api/v1/tracking/location",
      { trip_id: tripId, latitude, longitude, simulated },
      token,
    ).catch(() => setMsg("Location rejected. Check consent."));
  const toggleWatch = () => {
    if (!navigator.geolocation) {
      setMsg("Browser GPS unavailable");
      return;
    }
    if (watching && watchRef.current !== null) {
      navigator.geolocation.clearWatch(watchRef.current);
      watchRef.current = null;
      setWatching(false);
      setMsg("Continuous GPS watch stopped.");
      return;
    }
    setWatching(true);
    setMsg("Continuous GPS watch active (throttled every 10s)…");
    watchRef.current = navigator.geolocation.watchPosition(
      (p) => {
        const now = Date.now();
        if (now - lastWatchSent.current >= 10000) {
          lastWatchSent.current = now;
          send(p.coords.latitude, p.coords.longitude, false);
          setMsg(
            `GPS streamed (±${Math.round(p.coords.accuracy)} m accuracy)`,
          );
        }
      },
      () => {
        setWatching(false);
        setMsg("GPS watch failed. Check permission and HTTPS.");
      },
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 },
    );
  };
  const trail = events
    .slice()
    .reverse()
    .map((e) => [e.latitude, e.longitude] as [number, number]);
  const latest = events[0];
  return (
    <section className="panel wide">
      <h3>{t?.trackingTitle || "Location sharing"}</h3>
      {readOnly ? (
        <p>Read-only trip history, subject to driver consent.</p>
      ) : (
        <>
          <p>
            As the driver, enable sharing for this trip. Revoking deletes its
            history. Browser GPS requires HTTPS outside localhost and stops when backgrounded.
          </p>
          <div className="action-row">
            <button onClick={() => consent(true)}>Enable sharing</button>
            <button onClick={() => consent(false)}>Revoke</button>
            <button onClick={() => setActive(true)}>View history</button>
            <button
              disabled={!active}
              onClick={() => send(17.385 + Math.random() * 0.01, 78.4867, true)}
            >
              Send simulated location
            </button>
            <button
              disabled={!active}
              onClick={() =>
                navigator.geolocation
                  ? navigator.geolocation.getCurrentPosition(
                      (p) => send(p.coords.latitude, p.coords.longitude, false),
                      () => setMsg("Check GPS permission and HTTPS"),
                    )
                  : setMsg("GPS unavailable")
              }
            >
              Send GPS reading
            </button>
            <button disabled={!active} className="secondary" onClick={toggleWatch}>
              {watching ? "Stop GPS watch" : "Start live GPS watch"}
            </button>
          </div>
        </>
      )}
      <p role="status">{msg}</p>
      {latest && (
        <div className="map-wrap">
          <MapContainer
            center={[latest.latitude, latest.longitude]}
            zoom={9}
            scrollWheelZoom={false}
            style={{ height: "260px", width: "100%" }}
          >
            <TileLayer
              attribution="&copy; OpenStreetMap contributors"
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            {trail.length > 1 && (
              <Polyline
                positions={trail}
                pathOptions={{ color: "#173b54", weight: 3 }}
              />
            )}
            <Marker position={[latest.latitude, latest.longitude]}>
              <Popup>
                {latest.simulated ? "Simulated position" : "Browser GPS"} ·{" "}
                {new Date(latest.recorded_at).toLocaleString()}
              </Popup>
            </Marker>
          </MapContainer>
        </div>
      )}
      {events.map((e, i) => (
        <p key={i}>
          {i === 0 ? "Latest · " : ""}
          {e.simulated ? "Simulated" : "Browser GPS"} · {e.latitude.toFixed(4)},{" "}
          {e.longitude.toFixed(4)} · {new Date(e.recorded_at).toLocaleString()}{" "}
          {e.stale || Date.now() - Date.parse(e.recorded_at) > 300000 ? "· Stale" : ""}
        </p>
      ))}
    </section>
  );
}
function Health({
  token,
  role,
  t,
}: {
  token: string;
  role: string;
  t: Record<string, string>;
}) {
  const [health, show] = useState<any>();
  const [failure, warn] = useState("");
  const [alerts, setAlerts] = useState<any[]>([]);
  const [logs, setLogs] = useState<any[]>([]);
  const [note, setNote] = useState("Reviewed in administrator workspace");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvReport, setCsvReport] = useState<any>();
  const [csvMsg, setCsvMsg] = useState("");
  const load = () =>
    Promise.all([
      get("/api/v1/admin/fraud-alerts", token),
      get("/api/v1/admin/system-health", token),
      get("/api/v1/admin/audit-logs", token),
    ])
      .then(([queue, h, audit]) => {
        setAlerts(queue.alerts);
        show(h);
        setLogs(audit);
        warn("");
      })
      .catch(() => warn("Could not retrieve review queue or service health."));
  useEffect(() => {
    load();
  }, [token]);
  const review = (id: string, decision: string) =>
    post(
      `/api/v1/admin/fraud-alerts/${id}/review`,
      { decision, notes: note },
      token,
    ).then(load);
  const validateHistory = async (confirmDigest?: string) => {
    if (!csvFile) return;
    setCsvMsg("");
    try {
      const body = new FormData();
      body.append("file", csvFile);
      const url = confirmDigest
        ? `${API}/api/v1/admin/history?confirm_sha256=${encodeURIComponent(confirmDigest)}`
        : `${API}/api/v1/admin/history`;
      const r = await fetch(url, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body,
      });
      const payload = await r.json();
      if (!r.ok) {
        setCsvReport(payload.detail || payload);
        throw new Error(
          typeof payload.detail === "string"
            ? payload.detail
            : "CSV validation rejected confirmation.",
        );
      }
      setCsvReport(payload);
      setCsvMsg(
        payload.accepted
          ? "Historical CSV accepted and saved privately."
          : "Validation preview complete. Confirm SHA-256 to store.",
      );
    } catch (e: any) {
      setCsvMsg(e.message);
    }
  };
  return (
    <section className="workflow-grid">
      <div className="panel">
        <p className="eyebrow">TRUST & SAFETY</p>
        <h3>{t.reviewQueueTitle}</h3>
        {failure && <p role="alert">{failure}</p>}
        {health && (
          <p>
            Database {health.database} · Redis {health.redis} ·{" "}
            {health.routing_provider}
          </p>
        )}
        {health && !alerts.length && <p>No open flags.</p>}
        <p className="muted">
          Automated flags require human review; they are not fraud findings.
        </p>
        <label className="inline-note">
          Reviewer notes
          <input value={note} onChange={(e) => setNote(e.target.value)} />
        </label>
        <div className="action-row">
          <button onClick={load}>
            Refresh review queue <ShieldAlert size={16} />
          </button>
        </div>
        {alerts.map((a) => (
          <div className="event" key={a.id}>
            <ShieldAlert size={16} />
            <span>
              {a.type} · risk {a.risk_score}
            </span>
            <small>{a.explanation}</small>
            <button className="mini" onClick={() => review(a.id, "dismissed")}>
              Dismiss
            </button>
            <button className="mini" onClick={() => review(a.id, "resolved")}>
              Resolve
            </button>
            <button
              className="mini danger"
              onClick={() => review(a.id, "escalated")}
            >
              Escalate
            </button>
          </div>
        ))}
      </div>
      <div className="panel">
        <p className="eyebrow">HISTORICAL DATA IMPORT</p>
        <h3>Historical freight CSV validation</h3>
        <p className="muted">
          Required header: id,pickup_city,delivery_city,weight_tonnes,volume_m3,price_inr,created_at,cargo_type
        </p>
        <div className="action-row">
          <input
            type="file"
            accept=".csv,text/csv"
            aria-label="Historical CSV file"
            onChange={(e) => {
              setCsvFile(e.target.files?.[0] || null);
              setCsvReport(undefined);
            }}
          />
          <button disabled={!csvFile} onClick={() => validateHistory()}>
            Validate CSV
          </button>
          {csvReport && !csvReport.accepted && csvReport.error_count === 0 && (
            <button
              className="secondary"
              onClick={() => validateHistory(csvReport.sha256)}
            >
              Confirm import
            </button>
          )}
        </div>
        {csvMsg && <div className="workflow-message">{csvMsg}</div>}
        {csvReport && (
          <div className="route-result">
            <b>SHA-256: {csvReport.sha256?.slice(0, 16)}…</b> · Valid rows:{" "}
            {csvReport.valid_rows} · Errors: {csvReport.error_count} · Accepted:{" "}
            {String(csvReport.accepted)}
          </div>
        )}
      </div>
      <DocumentsPanel
        apiBase={API}
        token={token}
        role={role}
        title="Document verification queue"
      />
      <div className="panel wide">
        <p className="eyebrow">SECURITY AUDIT TRAIL</p>
        <h3>Recent audit logs</h3>
        {logs.slice(0, 20).map((l) => (
          <div className="record" key={l.id}>
            <ShieldAlert size={15} />
            <span>
              <b>{l.action}</b>
              <small>
                Resource {l.resource} · User {l.user_id || "system"} ·{" "}
                {new Date(l.created_at).toLocaleString()}
              </small>
            </span>
          </div>
        ))}
        {!logs.length && <div className="empty">No audit events recorded.</div>}
      </div>
    </section>
  );
}
function AuthPanel({
  onLogin,
  onClose,
}: {
  onLogin: (x: any) => void;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("truck_owner");
  const [organizationName, setOrganizationName] = useState("");
  const [phone, setPhone] = useState("");
  const [msg, setMsg] = useState("");
  const submit = () =>
    post(
      `/api/v1/auth/${mode}`,
      mode === "login"
        ? { email, password }
        : {
            name,
            email,
            password,
            role,
            organization_name: organizationName.trim() || undefined,
            phone: phone.trim() || undefined,
          },
    )
      .then(onLogin)
      .catch((e) => setMsg(e.message));
  return (
    <section className="auth-panel">
      <div>
        <p className="eyebrow">ACCOUNT ACCESS</p>
        <h3>
          {mode === "login" ? "Sign in to ReturnLoad" : "Create an account"}
        </h3>
      </div>
      <button
        aria-label="Close sign in"
        className="auth-close"
        onClick={onClose}
      >
        ×
      </button>
      {mode === "register" && (
        <>
          <label>
            Full name
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Your name"
            />
          </label>
          <label>
            Organization name (optional)
            <input
              value={organizationName}
              onChange={(e) => setOrganizationName(e.target.value)}
              placeholder="Deccan Freight Logistics"
            />
          </label>
          <label>
            Phone (optional)
            <input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+91-9000000000"
            />
          </label>
        </>
      )}
      <label>
        Email
        <input value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
      <label>
        Password
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      {mode === "register" && (
        <label>
          Role
          <select value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="truck_owner">Truck owner</option>
            <option value="shipper">Shipper</option>
          </select>
        </label>
      )}
      <div className="action-row">
        <button onClick={submit}>
          {mode === "login" ? "Sign in" : "Register"}
        </button>
        <button
          className="secondary"
          onClick={() => setMode(mode === "login" ? "register" : "login")}
        >
          {mode === "login" ? "Create account" : "Back to sign in"}
        </button>
      </div>
      <small className="muted">Voice navigation never submits a booking.</small>
      {msg && (
        <div role="alert" className="error">
          {msg}
        </div>
      )}
    </section>
  );
}
function csvDownload(name: string, rows: any[]) {
  if (!rows.length) return;
  const keys = Object.keys(rows[0]);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob(
      [
        [
          keys.join(","),
          ...rows.map((row) => keys.map((k) => csvCell(row[k])).join(",")),
        ].join("\n"),
      ],
      { type: "text/csv" },
    ),
  );
  link.download = name + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
function Compare({ token, trip, t }: any) {
  const [plans, set] = useState<any>(),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [form, change] = useState<any>({
    fuel_price_inr: 95,
    capacity_multiplier: 1,
    demand_multiplier: 1,
    operating_multiplier: 1,
    max_detour_km: trip.max_detour_km,
    delay_hours: 0,
  });
  const [scope, choose] = useState("trip");
  const [omit, setOmit] = useState("");
  const [jobs, setJobs] = useState<any[]>([]);
  const [fleet, setFleet] = useState<any[]>([]);
  useEffect(() => {
    Promise.all([get("/api/v1/bookings", token), get("/api/v1/trips", token)])
      .then(([records, ts]) => {
        setJobs(
          records.filter(
            (b: any) =>
              !["completed", "cancelled", "expired", "delivered"].includes(
                b.status,
              ),
          ),
        );
        setFleet(ts);
      })
      .catch((e) => fail(e.message));
  }, [token]);

  const [original, save] = useState<number>();
  const run = async () => {
    wait(true);
    fail("");
    set(null);
    try {
      set(
        await post(
          omit || scope === "off" || form.delay_hours
            ? "/api/v1/optimization/reoptimize"
            : "/api/v1/optimization/what-if",
          {
            ...form,
            trip_ids: scope === "trip" ? [trip.id] : [],
            cancelled_shipment_ids: omit ? [omit] : [],
            available_vehicle_ids:
              scope === "off"
                ? fleet
                    .filter((t) => t.vehicle_id !== trip.vehicle_id)
                    .map((t) => t.vehicle_id)
                : undefined,
          },
          token,
        ),
      );
    } catch (e: any) {
      fail(e.message);
    } finally {
      wait(false);
    }
  };
  const rows = Object.entries(plans || {}).map(([strategy, r]: any) => ({
    strategy,
    km: r.distance_km.toFixed(1),
    benefit: r.contribution,
    revenue: r.revenue,
    utilization: Math.round(r.utilization * 100),
    co2_kg: (r.litres * 2.68).toFixed(1),
    loads: r.shipment_ids.length,
    status: r.status,
  }));
  const routes =
    plans?.optimized.routes.map(({ stops, shipment_ids, ...r }: any) => ({
      ...r,
      loads: shipment_ids.join(" "),
      stops: JSON.stringify(stops),
    })) || [];
  return (
    <section className="panel wide">
      <h3>{t?.whatIfTitle || "What-if comparison"}</h3>
      {plans && (
        <button onClick={() => save(plans.optimized.contribution)}>
          Save comparison baseline
        </button>
      )}
      {plans && original !== undefined && (
        <p>
          Optimized change from saved plan ₹
          {(plans.optimized.contribution - original).toFixed(2)}
        </p>
      )}
      <p>
        Preview only. The base trip includes existing commitments. Rerun after
        changes. No booking is altered.
      </p>
      <div className="form-grid">
        <label>
          Vehicles
          <select
            value={scope}
            onChange={(e) => {
              choose(e.target.value);
              setOmit("");
              set(null);
            }}
          >
            <option value="trip">Current trip</option>
            <option value="fleet">All upcoming trips</option>
            <option value="off">Current vehicle unavailable</option>
          </select>
        </label>
        <label>
          Simulated cancellation
          <select
            value={omit}
            onChange={(e) => {
              setOmit(e.target.value);
              set(null);
            }}
          >
            <option value="">Keep all commitments</option>
            {jobs
              .filter((b) => scope !== "trip" || b.trip_id === trip.id)
              .map((b) => (
                <option value={b.shipment_id} key={b.id}>
                  {b.shipment_title}
                </option>
              ))}
          </select>
        </label>
        {Object.keys({ ...form, deadline_hours: 0 }).map((k) => (
          <label key={k}>
            {k.replaceAll("_", " ")}
            <input
              type="number"
              step="any"
              value={form[k] ?? ""}
              placeholder="Original"
              onChange={(e) => {
                set(null);
                change({
                  ...form,
                  [k]:
                    e.target.value === "" ? undefined : Number(e.target.value),
                });
              }}
            />
          </label>
        ))}
      </div>
      <button disabled={busy} onClick={run}>
        {busy ? "Planning…" : "Compare plans"}
      </button>
      <p role="status">{error}</p>
      {rows.map((r) => (
        <p key={r.strategy}>
          <b>{r.strategy === "empty" ? "Base trip" : r.strategy}</b> · {r.loads}{" "}
          loads · ₹{r.revenue} gross · ₹{r.benefit} extra · {r.km} km ·{" "}
          {r.utilization}% utilized · {r.co2_kg} kg CO₂ · {r.status}
        </p>
      ))}
      {plans && (
        <>
          <StrategyChart
            title="Strategy comparison (benefit vs CO₂)"
            rows={rows.map((r) => ({
              name: r.strategy === "empty" ? "Base trip" : r.strategy,
              benefit: Number(r.benefit),
              co2_kg: Number(r.co2_kg),
            }))}
          />
          <PlanDetails plans={plans} />
          <div className="action-row">
            <button onClick={() => csvDownload("optimization-environment", rows)}>
              Comparison CSV
            </button>
            <button
              onClick={() =>
                csvDownload(
                  "environmental-impact",
                  rows.map((r) => ({
                    strategy: r.strategy,
                    distance_km: r.km,
                    co2_kg: r.co2_kg,
                    utilization_pct: r.utilization,
                  })),
                )
              }
            >
              Environmental CSV
            </button>
            <button
              disabled={!routes.length}
              onClick={() => csvDownload("fleet-trips", routes)}
            >
              Fleet and trips CSV
            </button>
          </div>
        </>
      )}
    </section>
  );
}
function Reports({ token, trip, role, t }: any) {
  const [earnings, setEarnings] = useState<any>();
  const [invoices, setInvoices] = useState<any[]>([]);
  const [page, turn] = useState(0);
  const [earningsPage, setEarningsPage] = useState(0);
  const [benchmark, setBenchmark] = useState<any>();
  const [error, setError] = useState("");
  const load = () =>
    Promise.all([
      get("/api/v1/analytics/earnings", token),
      get("/api/v1/benchmark/strategies"),
      get("/api/v1/invoices", token),
    ])
      .then(([e, b, inv]) => {
        setEarnings(e);
        setBenchmark(b);
        setInvoices(inv);
      })
      .catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, [token]);
  const markPaid = (id: string) =>
    patch(`/api/v1/invoices/${id}/status`, { status: "paid" }, token)
      .then(load)
      .catch((e) => setError(e.message));
  const benchmarkSummary = ["empty", "first", "greedy", "optimized"]
    .map((strat) => {
      const group = (benchmark?.results || []).filter(
        (r: any) => r.strategy === strat,
      );
      if (!group.length) return null;
      const meanBenefit =
        group.reduce(
          (acc: number, r: any) => acc + r.incremental_financial_benefit_inr,
          0,
        ) / group.length;
      const meanCo2 =
        group.reduce((acc: number, r: any) => acc + r.co2_kg, 0) / group.length;
      return {
        name: strat,
        benefit: Number(meanBenefit.toFixed(2)),
        co2_kg: Number(meanCo2.toFixed(2)),
      };
    })
    .filter(Boolean) as { name: string; benefit: number; co2_kg: number }[];
  return (
    <section className="workflow-grid reports">
      <div className="panel">
        <p className="eyebrow">FINANCIAL REPORTING</p>
        <div className="action-row">
          <button onClick={() => window.print()}>Print / PDF</button>
          <button
            disabled={!earnings?.records.length}
            onClick={() => csvDownload("earnings", earnings.records)}
          >
            Earnings CSV
          </button>
          <button
            disabled={!earnings?.records.length}
            onClick={() =>
              csvDownload(
                "trip-report",
                earnings.records.map((r: any) => ({
                  trip_id: r.trip_id,
                  booking_id: r.booking_id,
                  status: r.status,
                  distance_km: r.distance_km,
                  revenue_inr: r.revenue_inr,
                  variable_expenses_inr: r.variable_expenses_inr,
                  contribution_inr: r.contribution_inr,
                })),
              )
            }
          >
            Trip report CSV
          </button>
        </div>
        <p>Completed loads only · estimated direct trip costs</p>
        <h3>{t?.earningsReportTitle || "Application-record earnings"}</h3>
        {earnings ? (
          <>
            <div className="result-grid">
              <Result
                label="Gross revenue"
                value={"₹" + earnings.gross_revenue_inr.toLocaleString()}
              />
              <Result
                label="Contribution"
                value={"₹" + earnings.contribution_inr.toLocaleString()}
              />
              <Result label="Records" value={String(earnings.records.length)} />
            </div>
            {earnings.records
              .slice(earningsPage * 6, earningsPage * 6 + 6)
              .map((r: any) => (
                <div className="record" key={r.booking_id}>
                  <IndianRupee size={15} />
                  <span>
                    <b>
                      {r.revenue_inr.toLocaleString()} · {r.status}
                    </b>
                    <small>
                      {r.distance_km} km · contribution ₹
                      {r.contribution_inr.toLocaleString()}
                    </small>
                  </span>
                </div>
              ))}
            {earnings.records.length > 6 && (
              <div className="action-row">
                <button
                  className="mini"
                  disabled={!earningsPage}
                  onClick={() => setEarningsPage(earningsPage - 1)}
                >
                  Previous
                </button>
                <button
                  className="mini"
                  disabled={(earningsPage + 1) * 6 >= earnings.records.length}
                  onClick={() => setEarningsPage(earningsPage + 1)}
                >
                  Next
                </button>
              </div>
            )}
          </>
        ) : (
          <div className="empty">Loading financial records…</div>
        )}
      </div>
      <div className="panel">
        <p className="eyebrow">ALGORITHM BENCHMARKING</p>
        <h3>{t?.benchmarkTitle || "Measured strategy comparison"}</h3>
        {benchmark && !benchmark.results.length && (
          <p>Run the synthetic benchmark to populate the comparison.</p>
        )}
        <a className="download" href={`${API}/api/v1/benchmark/strategies.csv`}>
          Download CSV
        </a>
        {benchmarkSummary.length > 0 && (
          <StrategyChart
            title="Synthetic benchmark mean benefit & CO₂"
            rows={benchmarkSummary}
          />
        )}
        {benchmark?.results?.length > 0 && (
          <>
            <p>
              Synthetic cases · {page + 1} /{" "}
              {Math.ceil(benchmark.results.length / 4)}
            </p>
            <div className="action-row">
              <button disabled={!page} onClick={() => turn(page - 1)}>
                Previous case
              </button>
              <button
                disabled={(page + 1) * 4 >= benchmark.results.length}
                onClick={() => turn(page + 1)}
              >
                Next case
              </button>
            </div>
          </>
        )}
        {benchmark?.results?.slice(page * 4, page * 4 + 4).map((r: any) => (
          <div className="record" key={r.strategy + r.seed + r.vehicles}>
            <BarChart3 size={15} />
            <span>
              <b>
                {r.strategy} · {r.vehicles} trucks · seed {r.seed}
              </b>
              <small>
                {r.shipments_completed} shipments · ₹
                {r.incremental_financial_benefit_inr.toLocaleString()}{" "}
                contribution · {r.solver_status}
              </small>
            </span>
          </div>
        ))}
        {error && (
          <div role="alert" className="error">
            {error}
          </div>
        )}
      </div>
      {trip && <Compare token={token} trip={trip} t={t} />}
      <div className="panel wide">
        <p className="eyebrow">SETTLEMENT & GST LEDGER</p>
        <h3>Freight invoices</h3>
        <div className="action-row">
          <button
            disabled={!invoices.length}
            onClick={() => csvDownload("invoices-ledger", invoices)}
          >
            Invoices CSV
          </button>
        </div>
        {!invoices.length ? (
          <div className="empty">
            No invoices issued yet. Issue a GST invoice from delivered or completed Bookings.
          </div>
        ) : (
          invoices.map((inv) => (
            <div className="record" key={inv.id}>
              <FileText size={15} />
              <span>
                <b>
                  {inv.invoice_number} · ₹{inv.total_payable_inr.toLocaleString()} payable ·{" "}
                  {inv.status}
                </b>
                <small>
                  Base ₹{inv.base_freight_inr} + GST ({inv.gst_rate_pct}%) ₹{inv.gst_inr} ·
                  TDS ₹{inv.tds_inr} · Net carrier payout ₹{inv.net_carrier_payout_inr}
                </small>
              </span>
              {inv.status === "issued" && ["shipper", "admin"].includes(role) && (
                <button className="mini" onClick={() => markPaid(inv.id)}>
                  Mark paid
                </button>
              )}
            </div>
          ))
        )}
      </div>
    </section>
  );
}
function RouteMap({ route }: { route: any }) {
  const points: [[number, number], ...[number, number][]] = [
    [route.origin_lat, route.origin_lon],
    ...(route.stops || [])
      .filter((s: any) => s.latitude !== undefined)
      .map((s: any) => [s.latitude, s.longitude] as [number, number]),
    [route.destination_lat, route.destination_lon],
  ];
  if (points.length < 2) return null;
  return (
    <div className="map-wrap">
      <MapContainer
        center={points[0]}
        zoom={7}
        scrollWheelZoom={false}
        style={{ height: "300px", width: "100%" }}
      >
        <TileLayer
          attribution="&copy; OpenStreetMap contributors"
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <Polyline
          positions={
            route.geometry?.coordinates?.map(([lon, lat]: number[]) => [
              lat,
              lon,
            ]) || points
          }
          pathOptions={{ color: "#20a26b", weight: 4 }}
        />
        {points.map((point, i) => (
          <Marker position={point} key={`${point[0]}-${point[1]}-${i}`}>
            <Popup>
              {i === 0
                ? "Origin"
                : i === points.length - 1
                  ? "Destination"
                  : `Stop ${i}`}
            </Popup>
          </Marker>
        ))}
      </MapContainer>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
