import { Component, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  fallback: ReactNode;
  name?: string;
}

interface State {
  error: Error | null;
}

/** Catches render/lifecycle errors from the subtree and renders a fallback
 * instead of unmounting the whole app. */
export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: { componentStack?: string }) {
    // eslint-disable-next-line no-console
    console.error(`[ErrorBoundary${this.props.name ? `: ${this.props.name}` : ""}]`, error, info?.componentStack ?? "");
  }

  render() {
    if (this.state.error) return this.props.fallback;
    return this.props.children;
  }
}
