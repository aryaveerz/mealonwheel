import { Moon, Sun } from 'lucide-react';
import { useTheme } from './ThemeProvider';
import { cn } from '@/lib/format';

export function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { theme, toggleTheme } = useTheme();
  const label = theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode';

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={label}
      title={label}
      className={cn(
        'inline-flex h-10 items-center justify-center border border-border-subtle bg-surface text-text-secondary transition-colors duration-150 hover:bg-elevated hover:text-text-primary',
        compact
          ? 'w-10 rounded-full'
          : 'min-w-[44px] gap-1.5 rounded-md px-2.5 text-xs font-medium'
      )}
    >
      {theme === 'dark' ? (
        <Sun className="h-4 w-4" aria-hidden="true" />
      ) : (
        <Moon className="h-4 w-4" aria-hidden="true" />
      )}
      {!compact && (
        <span className="hidden sm:inline">{theme === 'dark' ? 'Light' : 'Dark'}</span>
      )}
    </button>
  );
}
