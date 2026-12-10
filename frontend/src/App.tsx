import { useEffect, useState } from "react";
import { Activity, ArrowUpRight, Bot, Boxes, ShieldCheck } from "lucide-react";

type ApiState = "checking" | "online" | "offline";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export default function App() {
  const [apiState, setApiState] = useState<ApiState>("checking");

  useEffect(() => {
    const controller = new AbortController();

    fetch(apiBaseUrl + "/api/v1/health/live", { signal: controller.signal })
      .then((response) => {
        setApiState(response.ok ? "online" : "offline");
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setApiState("offline");
        }
      });

    return () => controller.abort();
  }, []);

  const statusText = {
    checking: "Checking API",
    online: "API connected",
    offline: "API unavailable",
  }[apiState];

  return (
    <main className="shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Nexus AI home">
          <span className="brand-mark">
            <Boxes size={19} strokeWidth={2.2} />
          </span>
          <span>Nexus<span className="brand-accent">AI</span></span>
        </a>
        <div className={"api-status " + apiState} aria-live="polite">
          <span className="status-dot" />
          {statusText}
        </div>
      </header>

      <section className="hero">
        <div className="eyebrow"><Activity size={14} /> FOUNDATION ONLINE</div>
        <h1>Support that moves<br /><span>your business forward.</span></h1>
        <p className="hero-copy">
          A focused workspace for customer conversations, business knowledge,
          and intelligent assistance.
        </p>
        <div className="service-card">
          <div className="service-icon"><Bot size={20} /></div>
          <div className="service-copy">
            <strong>Platform foundation</strong>
            <span>The API and workspace shell are ready for the next phase.</span>
          </div>
          <a href={apiBaseUrl + "/docs"} target="_blank" rel="noreferrer" aria-label="Open API docs">
            <ArrowUpRight size={18} />
          </a>
        </div>
      </section>

      <section className="capabilities" aria-label="Platform foundations">
        <article>
          <span className="capability-icon"><ShieldCheck size={18} /></span>
          <div><strong>Backend-led</strong><p>Business actions stay behind validated APIs.</p></div>
        </article>
        <article>
          <span className="capability-icon"><Boxes size={18} /></span>
          <div><strong>Modular by design</strong><p>Services are ready to grow by product phase.</p></div>
        </article>
        <article>
          <span className="capability-icon"><Activity size={18} /></span>
          <div><strong>Observable</strong><p>Health checks make service state inspectable.</p></div>
        </article>
      </section>

      <footer className="footer">
        <span>NEXUS AI · CUSTOMER SUPPORT PLATFORM</span>
        <span>PHASE 1 · FOUNDATION</span>
      </footer>
    </main>
  );
}
