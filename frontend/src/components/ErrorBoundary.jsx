import React from 'react';

/**
 * Application-level error boundary.
 *
 * A rendered scientific panel or page must never leave the visitor on a blank
 * white screen after a runtime error. This boundary shows an honest, English
 * status panel with a recovery action and keeps the surrounding navigation
 * alive. It does not fabricate data; it only reports that a section failed to
 * render and offers retry or navigation back to a known route.
 */
export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, message: error?.message || 'Rendering error' };
  }

  componentDidCatch(error, info) {
    // Keep a console trace for operators; never expose stack details to the visitor.
    console.error('TerraLux UI render error:', error, info?.componentStack || '');
  }

  handleReset = () => {
    this.setState({ hasError: false, message: '' });
    if (typeof this.props.onReset === 'function') {
      this.props.onReset();
    }
  };

  render() {
    if (!this.state.hasError) return this.props.children;

    return (
      <div
        className="min-h-[60vh] flex items-center justify-center p-6"
        role="alert"
        data-testid="error-boundary"
      >
        <div className="max-w-md w-full bg-white/[0.03] border border-white/10 rounded-2xl p-6 text-center space-y-4">
          <p className="font-serif text-white font-bold text-lg">Section unavailable</p>
          <p className="text-sm text-slate-400 leading-relaxed">
            This screen encountered a rendering problem and has been stopped to avoid showing
            incorrect scientific output. No data was changed. You can retry the screen or return
            to your parcel portfolio.
          </p>
          <p className="text-[11px] font-mono text-slate-500 break-words" data-testid="error-boundary-detail">
            {this.state.message}
          </p>
          <div className="flex gap-3 justify-center">
            <button
              type="button"
              onClick={this.handleReset}
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-medium"
              data-testid="error-boundary-retry"
            >
              Retry screen
            </button>
            <a
              href="/"
              className="px-4 py-2 rounded-xl border border-white/15 text-slate-200 text-sm hover:bg-white/5"
              data-testid="error-boundary-home"
            >
              Go to portfolio
            </a>
          </div>
        </div>
      </div>
    );
  }
}
