import { Bot, CheckSquare, History, LayoutDashboard, NotebookPen, Settings, Zap } from 'lucide-react';

export const PAGES = [
  ['dashboard', 'Dashboard', LayoutDashboard], ['assistant', 'AI Assistant', Bot], ['automation', 'Automation', Zap],
  ['notes', 'Notes', NotebookPen], ['tasks', 'Tasks', CheckSquare], ['history', 'History', History], ['settings', 'Settings', Settings],
] as const;

export default function Sidebar({ page }: { page: string }) {
  return (
    <nav className="sidebar" aria-label="Main">
      <div className="brand" aria-hidden="true">Æ</div>
      {PAGES.map(([id, label, Icon]) => (
        <a key={id} href={`#${id}`} className={page === id ? 'on' : ''} aria-current={page === id ? 'page' : undefined}>
          <Icon size={19} /><span>{label}</span>
        </a>
      ))}
    </nav>
  );
}
