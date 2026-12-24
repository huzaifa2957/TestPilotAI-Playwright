import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import HeroAnimation from "../components/landing/HeroAnimation";
import Logo from "../components/Logo";
import { PROJECT_FACTS } from "../content/projectFacts";

// M00 Landing page (Prompt 21; added to the mockup inventory, see docs/DECISIONS.md).
// Public. Text is written for this project from the SRS (vision statement 1.2, modules 1.7);
// it lists only implemented features, and the roadmap only planned SRS modules.

const REPO_URL = "https://github.com/dyb404/TestPilotAI";

const STEPS = [
  { title: "Upload an OpenAPI spec", body: "YAML or JSON, OpenAPI 3.x or Swagger 2.0. Invalid files are rejected with the exact location of the problem." },
  { title: "Infer the dependency graph", body: "Producer and consumer fields are matched by name, type and schema, so the graph knows which call feeds which." },
  { title: "Generate tests from schema rules", body: "Positive, negative, boundary and multi-step cases are derived from the constraints in the specification." },
  { title: "Execute and measure coverage", body: "Cases run in a valid order against your API, with verdicts, masked evidence and black-box coverage." },
];

const FEATURES = [
  { title: "OpenAPI 3 and Swagger 2 parsing", body: "Validates the specification, resolves local references and normalises both formats into one operation model." },
  { title: "Dependency inference you can inspect", body: "Every edge carries a confidence score and a plain-language reason, such as a resource match on an id field." },
  { title: "Ordered call sequences", body: "Authentication runs first, then create, read, update and delete. Cycles are broken at the weakest edge." },
  { title: "Positive, negative, boundary and multi-step tests", body: "Cases come from the schema rules of each operation, including minimum, maximum and length limits." },
  { title: "Masked request and response evidence", body: "Tokens, keys and passwords are masked before anything is logged, stored or shown." },
  { title: "Black-box coverage with numbers", body: "Operations, paths, parameters, value partitions and status codes, each shown as covered / total." },
  { title: "ML outcome prediction (offline)", body: "A Random Forest baseline predicts 2xx / 4xx / 5xx from pre-execution features, with its metrics reported." },
  { title: "LLM-assisted generation (optional)", body: "Gemini proposes extra cases, with Groq as the fallback and schema rules when no model is available." },
  { title: "Parallel execution", body: "Read-only cases run in ordered batches of up to four, and state-changing calls stay in sequence." },
];

const ROADMAP = [
  { title: "Security testing", body: "Authorization and injection checks, such as one user reading another user's data." },
  { title: "Load testing", body: "Scripted load profiles with response-time and error-rate thresholds." },
  { title: "Adaptive engine", body: "Choosing the next tests from earlier results to reach untested parts of an API." },
  { title: "AI recommendations", body: "Suggested fixes and follow-up tests based on the failures of a run." },
  { title: "Reports", body: "Exportable test and coverage reports for a session." },
];

function SectionLabel({ children }: { children: string }) {
  return <p className="font-mono text-xs uppercase tracking-[0.14em] text-teal">{children}</p>;
}

/** M00 Landing page. Signed-in visitors see "Open workspace" instead of "Get started". */
export default function Landing() {
  const { token } = useAuth();
  const primary = token ? { to: "/workspace", label: "Open workspace" } : { to: "/register", label: "Get started" };
  const btn = "inline-flex items-center justify-center rounded-ctl px-5 py-2.5 text-sm font-medium transition-colors";
  const btnPrimary = `${btn} border border-ink bg-ink text-white hover:bg-ink-hover`;
  const btnSecondary = `${btn} border border-line-strong bg-surface text-ink hover:bg-subtle`;
  // Buttons inside the dark nav bar only (the rest of the page keeps btnPrimary / btnSecondary).
  const navBtn = "inline-flex items-center justify-center rounded-ctl px-4 py-2 text-sm font-medium transition-colors";
  const navPrimary = `${navBtn} border border-white bg-white text-[#0B0E0E] hover:border-[#EFF0EB] hover:bg-[#EFF0EB]`;
  const navSecondary = `${navBtn} border border-white/30 bg-transparent text-white hover:bg-white/10`;

  return (
    <div className="bg-page text-fg">
      {/* a. Marketing nav */}
      <header className="topnav-dark sticky top-0 z-30 border-b border-white/[0.08] bg-[#0B0E0E] text-[#F5F5F4]">
        <div className="mx-auto flex h-16 max-w-[1200px] items-center justify-between px-8">
          <Logo to="/" inverted />
          <nav aria-label="Sections" className="flex items-center gap-8 text-sm text-[#B8BFB9]">
            <a href="#how" className="hover:text-white">
              How it works
            </a>
            <a href="#features" className="hover:text-white">
              Features
            </a>
            <a href="#roadmap" className="hover:text-white">
              Roadmap
            </a>
          </nav>
          <div className="flex items-center gap-5 text-sm">
            {token ? (
              <Link to="/workspace" className={navPrimary}>
                Open workspace
              </Link>
            ) : (
              <>
                <Link to="/signin" className={navSecondary}>
                  Sign in
                </Link>
                <Link to="/register" className={navPrimary}>
                  Create account
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main>
        {/* b. Hero */}
        <section className="mx-auto max-w-[1200px] px-8 pb-24 pt-24">
          <div className="grid grid-cols-[1.2fr_1fr] items-end gap-16">
            <h1 className="font-display text-[64px] font-normal leading-[1.02] tracking-display xl:text-[76px]">
              Every endpoint tested, in the order your API expects.
            </h1>
            <div>
              <p className="text-lg leading-relaxed text-fg-2">
                TestPilot AI reads your OpenAPI specification, works out which endpoints depend on each other and generates
                test cases that run in a valid order. Each response is checked against the contract, the evidence is stored with
                credentials masked, and coverage shows exactly how much of the API was exercised.
              </p>
              <div className="mt-8 flex gap-3">
                <Link to={primary.to} className={btnPrimary}>
                  {primary.label}
                </Link>
                <a href="#how" className={btnSecondary}>
                  See how it works
                </a>
              </div>
            </div>
          </div>

          {/* Prompt 22: live SVG illustration of a run (no video, no backend call) */}
          <figure className="mt-16">
            <div className="aspect-[16/9] overflow-hidden rounded-[16px] border border-white/[0.08] bg-[#0F1311]">
              <HeroAnimation />
            </div>
            <figcaption className="mt-3 text-sm text-fg-muted">
              Illustration of a test run against the demo bookstore API (BUG-03 and BUG-04 detected).
            </figcaption>
          </figure>
        </section>

        {/* c. How it works */}
        <section id="how" className="scroll-mt-16 border-t border-line py-24">
          <div className="mx-auto max-w-[1200px] px-8">
            <SectionLabel>How it works</SectionLabel>
            <h2 className="mt-3 max-w-2xl font-display text-5xl font-normal leading-tight tracking-display">
              From specification to coverage in four steps.
            </h2>
            <ol className="mt-14 grid grid-cols-4 gap-6">
              {STEPS.map((s, i) => (
                <li key={s.title} className="border-t border-ink pt-5">
                  <span className="font-mono text-sm text-teal">{String(i + 1).padStart(2, "0")}</span>
                  <h3 className="mt-3 font-display text-2xl font-normal tracking-display">{s.title}</h3>
                  <p className="mt-3 text-sm leading-relaxed text-fg-2">{s.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* d. Features (implemented only) */}
        <section id="features" className="scroll-mt-16 border-t border-line bg-surface py-24">
          <div className="mx-auto max-w-[1200px] px-8">
            <SectionLabel>Features</SectionLabel>
            <h2 className="mt-3 max-w-2xl font-display text-5xl font-normal leading-tight tracking-display">
              What is already built and tested.
            </h2>
            <div className="mt-14 grid grid-cols-3 gap-5">
              {FEATURES.map((f) => (
                <article key={f.title} className="rounded-card border border-line bg-page p-6">
                  <span className="block h-1 w-8 rounded-full bg-teal" aria-hidden />
                  <h3 className="mt-5 font-display text-xl font-medium tracking-display">{f.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-fg-2">{f.body}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* e. Project in numbers (src/content/projectFacts.ts, every value from a repo file) */}
        <section className="border-t border-line py-24">
          <div className="mx-auto max-w-[1200px] px-8">
            <SectionLabel>Project in numbers</SectionLabel>
            <h2 className="mt-3 max-w-2xl font-display text-5xl font-normal leading-tight tracking-display">
              Measured on this repository.
            </h2>
            <dl className="mt-14 grid grid-cols-4 divide-x divide-line-strong border-y border-line-strong">
              {PROJECT_FACTS.map((f) => (
                <div key={f.label} className="px-6 py-8 first:pl-0">
                  <dt className="sr-only">{f.label}</dt>
                  <dd>
                    <p className="font-display text-6xl font-normal tracking-display">{f.value}</p>
                    <p className="mt-3 text-sm font-medium text-fg">{f.label}</p>
                    <p className="mt-1 text-sm text-fg-2">{f.detail}</p>
                    <p className="mt-3 font-mono text-[11px] text-fg-muted">source: {f.source}</p>
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        {/* f. Roadmap (planned SRS modules, text only) */}
        <section id="roadmap" className="scroll-mt-16 border-t border-line bg-surface py-24">
          <div className="mx-auto grid max-w-[1200px] grid-cols-[1fr_1.6fr] gap-16 px-8">
            <div>
              <SectionLabel>Roadmap</SectionLabel>
              <h2 className="mt-3 font-display text-5xl font-normal leading-tight tracking-display">What comes next.</h2>
              <p className="mt-4 text-sm leading-relaxed text-fg-2">
                These modules are specified in the SRS and designed in the report. They are not part of the current build.
              </p>
            </div>
            <ul className="divide-y divide-line border-y border-line">
              {ROADMAP.map((r) => (
                <li key={r.title} className="flex items-start justify-between gap-6 py-5">
                  <div>
                    <h3 className="font-display text-xl font-normal tracking-display">{r.title}</h3>
                    <p className="mt-1 text-sm text-fg-2">{r.body}</p>
                  </div>
                  <span className="shrink-0 rounded-full border border-line-strong bg-subtle px-3 py-1 text-xs font-medium text-fg-2">
                    Planned - next phase
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* g. Call to action */}
        <section className="bg-band py-24 text-band-fg">
          <div className="mx-auto flex max-w-[1200px] items-center justify-between gap-10 px-8">
            <p className="max-w-2xl font-display text-5xl font-normal leading-tight tracking-display">
              Upload a specification and see your API&apos;s dependency map in minutes.
            </p>
            <Link to={primary.to} className={`${btn} shrink-0 border border-band-fg bg-band-fg text-ink hover:bg-white`}>
              {primary.label}
            </Link>
          </div>
        </section>
      </main>

      {/* h. Footer */}
      <footer className="border-t border-white/10 bg-band text-band-fg">
        <div className="mx-auto grid max-w-[1200px] grid-cols-[1.4fr_1fr_1fr] gap-10 px-8 py-14 text-sm">
          <div>
            <Logo inverted />
            <p className="mt-4 max-w-sm text-[#B8BEB9]">
              Final Year Project - BS Software Engineering, COMSATS University Islamabad
            </p>
          </div>
          <div>
            <p className="font-mono text-xs uppercase tracking-[0.14em] text-[#B8BEB9]">Team</p>
            <ul className="mt-3 space-y-1">
              <li>Muhammad Huzaifa</li>
              <li>Rai Sardar Ahmed</li>
            </ul>
            <p className="mt-5 font-mono text-xs uppercase tracking-[0.14em] text-[#B8BEB9]">Supervisor</p>
            <p className="mt-3">Dr. Najmun Nisa</p>
          </div>
          <div>
            <p className="font-mono text-xs uppercase tracking-[0.14em] text-[#B8BEB9]">Source</p>
            <a href={REPO_URL} target="_blank" rel="noreferrer" className="mt-3 inline-block underline underline-offset-2 hover:text-white">
              GitHub repository
            </a>
            <p className="mt-5 text-[#B8BEB9]">© 2026 TestPilot AI</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
