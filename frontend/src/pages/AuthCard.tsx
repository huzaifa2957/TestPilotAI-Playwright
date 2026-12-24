import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import Logo from "../components/Logo";

const POINTS = [
  "Upload an OpenAPI 3 or Swagger 2 specification and see it validated.",
  "Get a dependency map that puts authentication first and orders every call.",
  "Run generated tests with masked evidence and black-box coverage.",
];

/** Two-column frame of Sign in (M01) and Create account (M02): brand panel left, form right. */
export default function AuthCard({
  title,
  description,
  mockupId,
  children,
}: {
  title: string;
  description: string;
  mockupId: string;
  children: ReactNode;
}) {
  return (
    <div className="grid min-h-screen grid-cols-2 bg-page">
      <aside className="relative flex flex-col justify-between overflow-hidden border-r border-line-strong bg-subtle px-14 py-12">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-70"
          style={{
            backgroundImage:
              "radial-gradient(ellipse 60% 50% at 80% 90%, rgba(10,124,139,0.14), transparent 70%), radial-gradient(rgba(0,0,0,0.08) 1px, transparent 1px)",
            backgroundSize: "auto, 18px 18px",
          }}
        />
        <div className="relative">
          <Logo to="/" />
        </div>
        <div className="relative max-w-md">
          <p className="font-display text-5xl font-normal leading-[1.05] tracking-display text-fg">
            Test the whole API, in the order it actually runs.
          </p>
          <ul className="mt-10 space-y-4">
            {POINTS.map((p, i) => (
              <li key={p} className="flex gap-4 text-sm text-fg-2">
                <span className="mt-0.5 font-mono text-xs text-teal">{String(i + 1).padStart(2, "0")}</span>
                <span>{p}</span>
              </li>
            ))}
          </ul>
        </div>
        <Link to="/" className="relative text-sm text-teal underline-offset-2 hover:underline">
          ← Back to the home page
        </Link>
      </aside>

      <main className="flex items-center justify-center px-10 py-12">
        <div className="w-full max-w-[400px]">
          <p className="font-mono text-xs tracking-wider text-fg-muted">{mockupId}</p>
          <h1 className="mt-1 font-display text-4xl font-normal tracking-display">{title}</h1>
          <p className="mb-8 mt-2 text-sm text-fg-2">{description}</p>
          {children}
        </div>
      </main>
    </div>
  );
}
