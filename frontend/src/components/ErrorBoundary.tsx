import { AlertOctagon, RotateCw, X } from "lucide-react";
import { Component, type ErrorInfo, type ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
  componentStack: string | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  public override state: ErrorBoundaryState = {
    hasError: false,
    error: null,
    componentStack: null,
  };

  public static getDerivedStateFromError(error: Error): Partial<ErrorBoundaryState> {
    return { hasError: true, error };
  }

  public override componentDidCatch(error: Error, info: ErrorInfo): void {
    this.setState({
      error,
      componentStack: info.componentStack ?? null,
    });
  }

  private handleReload = (): void => {
    window.location.reload();
  };

  private handleReset = (): void => {
    this.setState({
      hasError: false,
      error: null,
      componentStack: null,
    });
  };

  public override render(): ReactNode {
    if (!this.state.hasError) {
      return this.props.children;
    }

    const isDev = import.meta.env.DEV;
    const stackText = [this.state.error?.message, this.state.error?.stack, this.state.componentStack]
      .filter((part): part is string => typeof part === "string" && part.trim().length > 0)
      .join("\n\n");

    return (
      <div className="app-shell">
        <main className="service-down-wrap" role="alert" aria-live="assertive">
          <section className="card service-down-card">
            <div className="service-down-badge-row">
              <span className="status-badge status-badge--abstained">
                <AlertOctagon size={13} aria-hidden="true" />
                <span>WORKBENCH RECOVERY</span>
              </span>
            </div>

            <h1 className="service-down-title">
              Something went wrong while rendering this view
            </h1>
            <p className="service-down-lead">
              Please reload the page or start a fresh research query. Your recent queries remain
              safe if stored locally.
            </p>

            {isDev && stackText.length > 0 && (
              <details className="stack-trace-details">
                <summary>Diagnostic details (for developers)</summary>
                <pre className="raw-json-pre">{stackText}</pre>
              </details>
            )}

            <div className="service-down-actions">
              <button type="button" className="btn-primary" onClick={this.handleReload}>
                <RotateCw size={14} aria-hidden="true" />
                <span>Reload Workbench</span>
              </button>
              <button type="button" className="btn-secondary" onClick={this.handleReset}>
                <X size={14} aria-hidden="true" />
                <span>Dismiss / Reset</span>
              </button>
            </div>
          </section>
        </main>
      </div>
    );
  }
}
