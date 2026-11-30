/// <reference types="vite/client" />
import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import { ErrorBoundary } from './ErrorBoundary'
import './design-system/tokens.css'
import './styles.css'

const isDevShowcase =
  import.meta.env.DEV &&
  typeof window !== 'undefined' &&
  new URLSearchParams(window.location.search).get('showcase') === '1';

async function renderApp() {
  if (isDevShowcase) {
    const { DesignSystemShowcase } = await import('./design-system/DesignSystemShowcase');
    ReactDOM.createRoot(document.getElementById('root')!).render(
      <React.StrictMode>
        <ErrorBoundary>
          <DesignSystemShowcase />
        </ErrorBoundary>
      </React.StrictMode>
    );
    return;
  }

  ReactDOM.createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
      <ErrorBoundary>
        <App />
      </ErrorBoundary>
    </React.StrictMode>
  );
}

renderApp();
