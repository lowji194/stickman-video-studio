import React from "react";
import ReactDOM from "react-dom/client";
import { Toaster } from "sonner";
import { TooltipProvider } from "@/components/ui/overlays";
import { ConfirmProvider } from "@/components/ui/confirm";
import App from "./App";
import "./index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <TooltipProvider delayDuration={300}>
      <ConfirmProvider>
        <App />
      </ConfirmProvider>
      <Toaster
        theme="dark"
        position="bottom-right"
        toastOptions={{
          classNames: {
            toast: "!bg-panel !text-fg !border-line-strong !rounded-lg !font-sans !shadow-pop",
            description: "!text-fg-2",
          },
        }}
      />
    </TooltipProvider>
  </React.StrictMode>,
);
