import { Suspense, lazy } from "react"
import { Navigate, Outlet, ScrollRestoration, createBrowserRouter, type RouteObject } from "react-router"
import { RouterProvider } from "react-router/dom"
import { LoginPage, SignupPage } from "./pages/AuthPage"
import Landing from "./pages/Landing"
import { NotFoundPage, PrivacyPage, RiskPage, TermsPage } from "./pages/LegalPage"
import SessionProvider from "./session/SessionProvider"
import { useSession } from "./session/context"

// Visitors to the public pages don't need to download the app.
const Workspace = lazy(() => import("./pages/Workspace"))
const Demo = lazy(() => import("./pages/Demo"))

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
      {
        path: "/demo",
        element: (
          <Suspense fallback={<p role="status" className="p-8 text-muted">Loading the demo...</p>}>
            <Demo />
          </Suspense>
        ),
      },
      { path: "/app/*", element: <RequireSession /> },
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
