import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { AssistantProvider } from './context/AssistantContext';
import './styles/app.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AssistantProvider><App /></AssistantProvider>
  </StrictMode>,
);
