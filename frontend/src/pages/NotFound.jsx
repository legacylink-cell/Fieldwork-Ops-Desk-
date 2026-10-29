import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <section className="wrap py-24" data-testid="not-found-page">
      <p className="kicker-accent">404</p>
      <h1 className="display text-5xl sm:text-7xl mt-4 font-medium">This page went missing in the filing cabinet.</h1>
      <Link to="/" className="btn-ink mt-10" data-testid="not-found-home-link">Back to the front page</Link>
    </section>
  );
}
