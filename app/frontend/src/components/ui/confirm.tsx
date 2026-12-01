import * as React from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";

/** Hộp xác nhận của app thay cho window.confirm():  if (!(await confirm({...}))) return; */
export type ConfirmOptions = {
  title: string;
  description?: React.ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "danger" | "default";
};

const Ctx = React.createContext<(o: ConfirmOptions) => Promise<boolean>>(() => Promise.resolve(false));

export const useConfirm = () => React.useContext(Ctx);

export function ConfirmProvider({ children }: { children: React.ReactNode }) {
  const [opts, setOpts] = React.useState<ConfirmOptions | null>(null);
  const resolver = React.useRef<((v: boolean) => void) | null>(null);

  const confirm = React.useCallback((o: ConfirmOptions) => {
    resolver.current?.(false);                       // hộp cũ còn mở thì coi như huỷ
    setOpts(o);
    return new Promise<boolean>((res) => {
      resolver.current = res;
    });
  }, []);

  const close = (v: boolean) => {
    resolver.current?.(v);
    resolver.current = null;
    setOpts(null);
  };

  const danger = (opts?.tone ?? "danger") === "danger";
  return (
    <Ctx.Provider value={confirm}>
      {children}
      <DialogPrimitive.Root open={opts !== null} onOpenChange={(o) => !o && close(false)}>
        <DialogPrimitive.Portal>
          <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-[#05070c]/70 animate-fade-in" />
          <DialogPrimitive.Content
            role="alertdialog"
            className="fixed left-1/2 top-1/2 z-50 flex w-[min(440px,calc(100vw-32px))] -translate-x-1/2 -translate-y-1/2 flex-col gap-5 rounded-lg bg-panel p-5 shadow-pop animate-pop-in focus:outline-none"
          >
            <div className="flex gap-4">
              {danger && (
                <div className="grid size-10 shrink-0 place-items-center rounded-md bg-danger/15 text-danger">
                  <TriangleAlert className="size-5" />
                </div>
              )}
              <div className="flex min-w-0 flex-col gap-1.5 pt-0.5">
                <DialogPrimitive.Title className="text-md font-semibold">{opts?.title}</DialogPrimitive.Title>
                {opts?.description && (
                  <DialogPrimitive.Description className="text-sm leading-relaxed text-fg-2">
                    {opts.description}
                  </DialogPrimitive.Description>
                )}
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => close(false)}>
                {opts?.cancelLabel ?? "Huỷ"}
              </Button>
              {/* nút xác nhận nhận focus đầu tiên: Enter để đồng ý, Esc để huỷ */}
              <Button
                autoFocus
                variant={danger ? "danger" : "primary"}
                className={danger ? "!bg-danger !text-white hover:!bg-danger/90" : undefined}
                onClick={() => close(true)}
              >
                {opts?.confirmLabel ?? "Đồng ý"}
              </Button>
            </div>
          </DialogPrimitive.Content>
        </DialogPrimitive.Portal>
      </DialogPrimitive.Root>
    </Ctx.Provider>
  );
}
