import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import RequireAuth from "./auth/RequireAuth";
import AppLayout from "./components/AppLayout";
import { Spinner } from "./components/ui";
import ApiSetup from "./pages/ApiSetup";
import Coverage from "./pages/Coverage";
import Landing from "./pages/Landing";
import NewSession from "./pages/NewSession";
import Register from "./pages/Register";
import Results from "./pages/Results";
import SignIn from "./pages/SignIn";
import Workspace from "./pages/Workspace";

// React Flow + elkjs are only needed on M09: load them in their own chunk.
const DependencyMap = lazy(() => import("./pages/DependencyMap"));

/** Routes: public landing (M00, Prompt 21), sign-in/register, then the app screens (Prompts 13-14). */
export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/signin" element={<SignIn />} />
        <Route path="/register" element={<Register />} />
        <Route element={<RequireAuth />}>
          <Route element={<AppLayout />}>
            <Route path="/workspace" element={<Workspace />} />
            <Route path="/projects/:id/setup" element={<ApiSetup />} />
            <Route path="/projects/:id/dependencies" element={<Suspense fallback={<Spinner />}><DependencyMap /></Suspense>} />
            <Route path="/projects/:id/sessions/new" element={<NewSession />} />
            <Route path="/projects/:id/coverage" element={<Coverage />} />
            <Route path="/sessions/:id/results" element={<Results />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AuthProvider>
  );
}
