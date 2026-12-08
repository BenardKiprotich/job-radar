import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";
import { cn } from "@/lib/utils";

const KEY = "jobradar:theme";
type Theme = "dark" | "light";

function apply(theme: Theme) {
  const root = document.documentElement;
  root.classList.toggle("light", theme === "light");
  root.classList.toggle("dark", theme === "dark");
}

/** Dark by default; the choice is remembered (an inline script in <head> applies it before paint). */
export function ThemeToggle({ className }: { className?: string }) {
  const [theme, setTheme] = useState<Theme>("dark");
  useEffect(() => {
    try {
      if (localStorage.getItem(KEY) === "light") setTheme("light");
    } catch {
      /* ignore */
    }
  }, []);
  const choose = (next: Theme) => {
    setTheme(next);
    apply(next);
    try {
      localStorage.setItem(KEY, next);
    } catch {
      /* ignore */
    }
  };
  const light = theme === "light";
  return (
    <button
      type="button"
      onClick={() => choose(light ? "dark" : "light")}
      aria-label={light ? "Switch to the dark theme" : "Switch to the light theme"}
      title={light ? "Dark theme" : "Light theme"}
      className={cn(
        "inline-flex size-8 items-center justify-center rounded-md border border-border text-muted-foreground transition-colors hover:text-foreground [&_svg]:size-4",
        className,
      )}
    >
      {light ? <Moon /> : <Sun />}
    </button>
  );
}

/** Runs before first paint so a saved light theme does not flash dark. */
export const THEME_BOOT_SCRIPT = `try{if(localStorage.getItem("${KEY}")==="light"){var r=document.documentElement;r.classList.remove("dark");r.classList.add("light")}}catch(e){}`;

/** The theme currently applied to <html>, kept in sync with the toggle. */
export function useThemeName(): Theme {
  const [theme, setTheme] = useState<Theme>("dark");
  useEffect(() => {
    const root = document.documentElement;
    const read = () => setTheme(root.classList.contains("light") ? "light" : "dark");
    read();
    const observer = new MutationObserver(read);
    observer.observe(root, { attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
  }, []);
  return theme;
}
