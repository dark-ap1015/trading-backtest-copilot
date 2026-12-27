import { Suspense, lazy } from "react"
import { Navigate, Outlet, ScrollRestoration, createBrowserRouter, type RouteObject } from "react-router"
import { RouterProvider } from "react-router/dom"
import { LoginPage, SignupPage } from "./pages/AuthPage"
import Landing from "./pages/Landing"
import { NotFoundPage, PrivacyPage, RiskPage, TermsPage } from "./pages/LegalPage"
import SessionProvider from "./session/SessionProvider"
import { useSession } from "./session/context"

// The app brings a large chart library, so visitors to the public pages don't download it.
const Workspace = lazy(() => import("./pages/Workspace"))

function Root() {
  return (
    <SessionProvider>
      <Outlet />
      <ScrollRestoration />
    </SessionProvider>
  )
}

function RequireSession() {
  const { status, check } = useSession()
  if (status === "signedOut") return <Navigate to="/login" replace />
  if (status === "offline") {
    return (
      <main className="container-page flex min-h-dvh flex-col items-start justify-center">
        <h1 className="h2">We can't reach the server.</h1>
        <p className="mt-3 mb-7 text-muted">Check your connection, then try again. Your saved tests are not affected.</p>
        <button type="button" className="btn-primary" onClick={check}>
          Try again
        </button>
      </main>
    )
  }
  const loading = (
    <p role="status" className="p-8 text-muted">
      Loading...
    </p>
  )
  if (status === "checking") return loading
  return (
    <Suspense fallback={loading}>
      <Workspace />
    </Suspense>
  )
}

const routes: RouteObject[] = [
  {
    element: <Root />,
    children: [
      { path: "/", element: <Landing /> },
      { path: "/login", element: <LoginPage /> },
      { path: "/signup", element: <SignupPage /> },
      { path: "/app", element: <RequireSession /> },
      { path: "/terms", element: <TermsPage /> },
      { path: "/privacy", element: <PrivacyPage /> },
      { path: "/risk", element: <RiskPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]

const router = createBrowserRouter(routes)

export default function App() {
  return <RouterProvider router={router} />
}
