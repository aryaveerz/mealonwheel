import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { initSupabaseAuth } from './lib/supabase';
import './index.css';

async function start(): Promise<void> {
  await initSupabaseAuth();
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>
  );
}

void start();
