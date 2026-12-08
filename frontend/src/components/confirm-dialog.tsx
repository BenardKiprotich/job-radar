import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Input, buttonVariants } from "@/components/kit";

export interface ConfirmOptions {
  title: string;
  description?: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  /** "danger" (red button) for anything that deletes or cannot be undone. */
  tone?: "danger" | "default";
  /** The user must type this phrase before the confirm button works. */
  requireText?: string;
}

type Confirm = (options: ConfirmOptions) => Promise<boolean>;

const ConfirmContext = createContext<Confirm>(() => Promise.resolve(false));

/** `const confirm = useConfirm(); if (await confirm({...})) …` — replaces window.confirm. */
export const useConfirm = () => useContext(ConfirmContext);

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [options, setOptions] = useState<ConfirmOptions | null>(null);
  const [typed, setTyped] = useState("");
  const resolver = useRef<((ok: boolean) => void) | null>(null);

  const confirm = useCallback<Confirm>((o) => {
    // A second request while one is open cancels the first (never leaves a promise hanging).
    resolver.current?.(false);
    setTyped("");
    setOptions(o);
    return new Promise<boolean>((resolve) => {
      resolver.current = resolve;
    });
  }, []);

  const settle = (ok: boolean) => {
    resolver.current?.(ok);
    resolver.current = null;
    setOptions(null);
  };

  const o = options;
  const blocked = !!o?.requireText && typed.trim() !== o.requireText;
  return (
    <ConfirmContext.Provider value={confirm}>
      {children}
      <AlertDialog open={o !== null} onOpenChange={(open) => !open && settle(false)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{o?.title}</AlertDialogTitle>
            {o?.description && (
              <AlertDialogDescription asChild>
                <div className="text-sm text-muted-foreground">{o.description}</div>
              </AlertDialogDescription>
            )}
          </AlertDialogHeader>
          {o?.requireText && (
            <label className="block text-sm">
              <span className="mb-1.5 block text-muted-foreground">
                Type <code className="font-mono text-foreground">{o.requireText}</code> to confirm
              </span>
              <Input
                autoFocus
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                aria-label="Confirmation phrase"
              />
            </label>
          )}
          <AlertDialogFooter>
            <AlertDialogCancel className={buttonVariants({ variant: "secondary" })}>
              {o?.cancelLabel ?? "Cancel"}
            </AlertDialogCancel>
            <AlertDialogAction
              disabled={blocked}
              onClick={() => settle(true)}
              className={buttonVariants({
                variant: o?.tone === "danger" ? "destructive" : "primary",
              })}
            >
              {o?.confirmLabel ?? "Confirm"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </ConfirmContext.Provider>
  );
}
