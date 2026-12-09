import { Component } from "react";

/**
 * Keeps a single broken page from blanking the whole product.
 *
 * ## React only supports error boundaries as class components, so anything
 * thrown while rendering lands here instead of a white screen.
 */
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error("MaziwaLog render error:", error, info?.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;

    return (
      <main className="loading-screen" role="alert">
        <img className="brand-can" src="/logo-mark.png" alt="" />
        <p>Something went wrong while drawing this screen.</p>
        <p style={{ maxWidth: 460, textAlign: "center" }}>{error.message}</p>
        <button
          type="button"
          className="auth-submit"
          style={{ width: "auto", padding: "0 22px" }}
          onClick={() => window.location.reload()}
        >
          Reload MaziwaLog
        </button>
      </main>
    );
  }
}
