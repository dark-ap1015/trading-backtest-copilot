import { brand } from "../config/brand"

/** What an account sees on every page except Account until it is approved. */
export default function Waitlisted({ emailUpdates, closed }: { emailUpdates: boolean; closed: boolean }) {
  if (closed) {
    return (
      <div className="container-page max-w-[640px] py-12">
        <h1 className="text-[28px] leading-tight lg:text-[38px]">Your account isn't approved</h1>
        <p className="mt-3">It can't run tests. You can delete it under Account.</p>
      </div>
    )
  }
  return (
    <div className="container-page max-w-[640px] py-12">
      <h1 className="text-[28px] leading-tight lg:text-[38px]">You're on the waitlist</h1>
      <p className="mt-3">
        Your account is saved. We're letting a few traders in at a time, and you can run tests once yours is approved.
      </p>
      <p className="mt-3 text-muted">
        {emailUpdates
          ? "We'll email you when your account is approved. Check your spam folder too."
          : "We won't email you, so log in again later to check."}{" "}
        You can delete your account under Account.
      </p>
      {brand.supportEmail && (
        <p className="mt-3 text-muted">
          Questions?{" "}
          <a className="link break-all" href={`mailto:${brand.supportEmail}`}>
            {brand.supportEmail}
          </a>
        </p>
      )}
    </div>
  )
}
