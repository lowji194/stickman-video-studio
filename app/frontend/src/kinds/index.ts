import type { ComponentType } from "react";
import type { LucideIcon } from "lucide-react";
import { PenTool } from "lucide-react";
import type { Config } from "@/api";
import HanddrawnComposer from "@/kinds/handdrawn/Composer";
import HanddrawnStudio from "@/kinds/handdrawn/Studio";

/**
 * Các loại video. Mỗi loại có khung tạo dự án ở trang chủ (Composer) và màn hình làm việc (Studio);
 * phía máy chủ là gói tương ứng trong app/backend/kinds/. Dự án cũ không có "kind" là loại vẽ tay.
 */
export type ComposerProps = {
  config: Config | null;
  onCreated: (projectId: string) => void;
  onOpenSettings: (tab: "voice" | "claude") => void;
};

export type StudioProps = {
  id: string;
  config: Config | null;
  onChange: () => void;
  onHome: () => void;
  onOpenSettings: () => void;
};

export type Kind = {
  id: string;
  label: string;
  icon: LucideIcon;
  Composer: ComponentType<ComposerProps>;
  Studio: ComponentType<StudioProps>;
};

export const KINDS: Kind[] = [
  { id: "handdrawn", label: "Vẽ tay", icon: PenTool, Composer: HanddrawnComposer, Studio: HanddrawnStudio },
];

export const kindById = (id?: string | null): Kind => KINDS.find((k) => k.id === id) ?? KINDS[0];
