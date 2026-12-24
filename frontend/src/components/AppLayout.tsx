import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Link, NavLink, Outlet, useMatch, useNavigate } from "react-router-dom";
import { listProjects, listSessions } from "../api/endpoints";
import type { ProjectOut } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import Logo from "./Logo";

/** Lets a screen give the shell its breadcrumb (e.g. [project name, screen name]). */
const CrumbContext = createContext<(crumbs: string[]) => void>(() => undefined);
export const useSetBreadcrumb = () => useContext(CrumbContext);

/**
 * Project navigation state for the top bar and project tabs: which project is open (from the URL,
 * or set by a screen whose URL has no project id such as /sessions/:id/results) and its latest session.
 */
interface ProjectNav {
  setProjectId: (id: number | null) => void;
  refreshSessions: () => void;
}
const ProjectNavContext = createContext<ProjectNav>({ setProjectId: () => undefined, refreshSessions: () => undefined });
export const useProjectNav = () => useContext(ProjectNavContext);

/** Closes a popover on outside click or Escape. */
function usePopover() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return { open, setOpen, ref };
}

const Chevron = () => (
  <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" className="text-[#B8BFB9]">
    <path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
  </svg>
);

function Menu({ open, children, align = "left" }: { open: boolean; children: ReactNode; align?: "left" | "right" }) {
  if (!open) return null;
  return (
    <div
      role="menu"
      className={`absolute top-full z-40 mt-2 min-w-[220px] rounded-card border border-line bg-surface p-1.5 shadow-float ${
        align === "right" ? "right-0" : "left-0"
      }`}
    >
      {children}
    </div>
  );
}

/** Project switcher dropdown showing the current project (same list call as M05). */
function ProjectSwitcher({ projectId, projects }: { projectId: number; projects: ProjectOut[] | null }) {
  const { open, setOpen, ref } = usePopover();
  const navigate = useNavigate();
  const current = projects?.find((p) => p.id === projectId);
  return (
    <div ref={ref} className="relative">
      <button
        className="flex max-w-[260px] items-center gap-2 rounded-ctl border border-white/30 bg-transparent px-3 py-1.5 text-sm hover:bg-white/10"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="text-[#B8BFB9]">Project</span>
        <span className="truncate font-medium text-white">{current?.name ?? `#${projectId}`}</span>
        <Chevron />
      </button>
      <Menu open={open}>
        <p className="px-3 pb-1 pt-1.5 text-xs font-medium uppercase tracking-wider text-fg-muted">Switch project</p>
        {projects === null && <p className="px-3 py-2 text-sm text-fg-2">Loading…</p>}
        {projects?.map((p) => (
          <button
            key={p.id}
            role="menuitem"
            onClick={() => {
              setOpen(false);
              navigate(`/projects/${p.id}/setup`);
            }}
            className={`flex w-full items-center justify-between gap-3 rounded-ctl px-3 py-2 text-left text-sm hover:bg-subtle ${
              p.id === projectId ? "font-medium text-fg" : "text-fg-2"
            }`}
          >
            <span className="truncate">{p.name}</span>
            {p.id === projectId && <span className="text-xs text-teal">Current</span>}
          </button>
        ))}
        <div className="my-1 border-t border-line" />
        <button
          role="menuitem"
          onClick={() => {
            setOpen(false);
            navigate("/workspace");
          }}
          className="w-full rounded-ctl px-3 py-2 text-left text-sm text-teal hover:bg-subtle"
        >
          All projects
        </button>
      </Menu>
    </div>
  );
}

/** Signed-in email with a "Sign out" item (client-side only: clears the token). */
function AccountMenu({ email, onSignOut }: { email: string; onSignOut: () => void }) {
  const { open, setOpen, ref } = usePopover();
  return (
    <div ref={ref} className="relative">
      <button
        className="group flex items-center gap-2 rounded-ctl px-2.5 py-1.5 text-sm hover:bg-white/10"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-white/15 font-mono text-xs text-[#F5F5F4]" aria-hidden>
          {email.slice(0, 1).toUpperCase()}
        </span>
        <span className="font-mono text-xs text-[#B8BFB9] group-hover:text-white">{email}</span>
        <Chevron />
      </button>
      <Menu open={open} align="right">
        <p className="px-3 pb-1 pt-1.5 text-xs text-fg-muted">Signed in as</p>
        <p className="truncate px-3 pb-2 font-mono text-xs text-fg">{email}</p>
        <div className="my-1 border-t border-line" />
        <button role="menuitem" onClick={onSignOut} className="w-full rounded-ctl px-3 py-2 text-left text-sm text-fg hover:bg-subtle">
          Sign out
        </button>
      </Menu>
    </div>
  );
}

interface TabItem {
  label: string;
  to?: string; // undefined = shown disabled with `hint` as tooltip
  hint?: string;
  active?: boolean; // forced active (Results on /sessions/:id/results)
}

/** Project tabs row; the active tab gets a teal underline. */
function ProjectTabs({ items }: { items: TabItem[] }) {
  const base = "-mb-px inline-block border-b-2 px-1 py-3 text-sm transition-colors";
  return (
    <nav aria-label="Project" className="flex gap-7">
      {items.map((t) =>
        t.to ? (
          <NavLink
            key={t.label}
            to={t.to}
            end={false}
            className={({ isActive }) =>
              `${base} ${isActive || t.active ? "border-teal font-medium text-fg" : "border-transparent text-fg-2 hover:text-fg"}`
            }
          >
            {t.label}
          </NavLink>
        ) : (
          <span key={t.label} className={`${base} cursor-not-allowed border-transparent text-fg-faint`} title={t.hint} aria-disabled="true">
            {t.label}
          </span>
        ),
      )}
    </nav>
  );
}

/** App shell (replaces the SRS UI-3 sidebar, see DECISIONS): top bar, project tabs, breadcrumb. */
export default function AppLayout() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const [crumbs, setCrumbs] = useState<string[]>([]);
  const projectMatch = useMatch("/projects/:id/*");
  const onResults = useMatch("/sessions/:id/results") != null;
  const onWorkspace = useMatch("/workspace") != null;
  const [navProjectId, setNavProjectId] = useState<number | null>(null);
  const urlProjectId = projectMatch?.params.id ? Number(projectMatch.params.id) : null;
  // Inside a project = a /projects/:id route, or a results page that reported its project.
  const projectId = urlProjectId ?? (onResults ? navProjectId : null);
  const [latestSessionId, setLatestSessionId] = useState<number | null>(null);
  const [sessionsTick, setSessionsTick] = useState(0);
  const [projects, setProjects] = useState<ProjectOut[] | null>(null);

  useEffect(() => {
    if (urlProjectId != null) setNavProjectId(urlProjectId);
  }, [urlProjectId]);

  // Prompt 23: inside a project, start the Dependency Map's ELK worker when the browser is idle,
  // so its one-off start-up (~0.5 s) is done before the user opens M09.
  const inProject = urlProjectId != null;
  useEffect(() => {
    if (!inProject) return;
    const warm = () => void import("../lib/elkLayout").then((m) => m.prewarmElk());
    const idle = window.requestIdleCallback ?? ((cb: () => void) => window.setTimeout(cb, 1500));
    idle(warm);
  }, [inProject]);

  useEffect(() => {
    setLatestSessionId(null);
    if (projectId == null || Number.isNaN(projectId)) return;
    let cancelled = false;
    listSessions(projectId)
      .then((rows) => !cancelled && setLatestSessionId(rows.length ? Math.max(...rows.map((r) => r.id)) : null))
      .catch(() => undefined); // the Results tab simply stays disabled
    return () => {
      cancelled = true;
    };
  }, [projectId, sessionsTick]);

  // Project list for the switcher; reloaded when the open project changes (e.g. after creating one).
  useEffect(() => {
    if (projectId == null) return;
    let cancelled = false;
    listProjects()
      .then((rows) => !cancelled && setProjects(rows))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  const refreshSessions = useCallback(() => setSessionsTick((t) => t + 1), []);
  const nav = useMemo<ProjectNav>(() => ({ setProjectId: setNavProjectId, refreshSessions }), [refreshSessions]);

  const tabs: TabItem[] = projectId
    ? [
        { label: "API Setup", to: `/projects/${projectId}/setup` },
        { label: "Dependency Map", to: `/projects/${projectId}/dependencies` },
        { label: "New Session", to: `/projects/${projectId}/sessions/new` },
        {
          label: "Results",
          to: latestSessionId ? `/sessions/${latestSessionId}/results` : undefined,
          hint: "Run a test session first",
          active: onResults,
        },
        { label: "Coverage", to: `/projects/${projectId}/coverage${latestSessionId ? `?session=${latestSessionId}` : ""}` },
      ]
    : [];

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30">
        {/* Dark top bar (P21 follow-up, see DECISIONS); the project tabs row below keeps the light design. */}
        <div className="topnav-dark grid h-16 grid-cols-[1fr_auto_1fr] items-center border-b border-white/[0.08] bg-[#0B0E0E] px-8 text-[#F5F5F4]">
          <div>
            <Logo to="/workspace" inverted />
          </div>
          <div className="flex items-center gap-3">
            <NavLink
              to="/workspace"
              className={`-mb-px border-b-2 px-3 py-1.5 text-sm transition-colors ${
                onWorkspace ? "border-[#5FD4E0] font-medium text-[#F5F5F4]" : "border-transparent text-[#B8BFB9] hover:text-white"
              }`}
            >
              Workspace
            </NavLink>
            {projectId != null && <ProjectSwitcher projectId={projectId} projects={projects} />}
          </div>
          <div className="flex justify-end">
            <AccountMenu
              email={user?.email ?? "…"}
              onSignOut={() => {
                signOut();
                navigate("/");
              }}
            />
          </div>
        </div>
        {projectId != null && (
          <div className="border-b border-line-strong bg-surface px-8">
            <ProjectTabs items={tabs} />
          </div>
        )}
      </header>

      <div className="px-8 pt-5">
        <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-xs text-fg-muted">
          <Link to="/workspace" className="hover:text-teal">
            Workspace
          </Link>
          {crumbs.map((c, i) => (
            <span key={`${c}-${i}`} className="flex items-center gap-2">
              <span aria-hidden className="text-fg-faint">
                /
              </span>
              <span className={i === crumbs.length - 1 ? "font-medium text-fg" : ""}>{c}</span>
            </span>
          ))}
        </nav>
      </div>
      <main className="flex-1 px-8 pb-12 pt-4">
        <CrumbContext.Provider value={setCrumbs}>
          <ProjectNavContext.Provider value={nav}>
            <Outlet />
          </ProjectNavContext.Provider>
        </CrumbContext.Provider>
      </main>
    </div>
  );
}
