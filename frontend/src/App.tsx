import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import Sidebar, { PAGES } from './components/Sidebar';
import StatusIndicator from './components/StatusIndicator';
import { useAssistant } from './context/AssistantContext';
import AssistantPage from './pages/AssistantPage';
import AutomationPage from './pages/AutomationPage';
import DashboardPage from './pages/DashboardPage';
import HistoryPage from './pages/HistoryPage';
import NotesPage from './pages/NotesPage';
import SettingsPage from './pages/SettingsPage';
import TasksPage from './pages/TasksPage';

const VIEWS = { dashboard: DashboardPage, assistant: AssistantPage, automation: AutomationPage, notes: NotesPage, tasks: TasksPage, history: HistoryPage, settings: SettingsPage };
const current = () => (PAGES.some(([id]) => `#${id}` === location.hash) ? location.hash.slice(1) : 'dashboard') as keyof typeof VIEWS;

export default function App() {
  const [page, setPage] = useState(current);
  const { toast, state } = useAssistant();
  useEffect(() => {
    const change = () => setPage(current());
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);
  // voice activation brings the command centre forward
  useEffect(() => { if (state === 'LISTENING' && current() !== 'assistant') location.hash = 'dashboard'; }, [state]);
  const View = VIEWS[page];
  return (
    <div className="shell">
      <Sidebar page={page} />
      <main>
        <StatusIndicator />
        <motion.div key={page} className="view" initial={{ opacity: 0 }} animate={{ opacity: 1 }}><View /></motion.div>
      </main>
      <AnimatePresence>
        {toast && <motion.div className="toast" role="alert" initial={{ y: 20, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ opacity: 0 }}>{toast}</motion.div>}
      </AnimatePresence>
    </div>
  );
}
