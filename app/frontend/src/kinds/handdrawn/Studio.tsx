import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Download, Film, PenLine, RotateCcw, Square } from "lucide-react";
import { api, Config, FinishSettings, fileUrl, SettingsPatch, formatDuration, Project, Shot, speechSec, STATUS, TtsChoice, scriptApi } from "@/api";
import { Button } from "@/components/ui/button";
import { Badge, Progress, Segmented } from "@/components/ui/controls";
import { UsagePopover } from "@/components/UsagePopover";
import { DesignActions } from "@/components/DesignActions";
import { ScriptStep } from "@/components/ScriptStep";
import { BusyOverlay, RenderCard, WorkingChip, useJobToasts } from "@/components/Working";
import { HeaderLabel, StudioBody, StudioHeader, titleInputCls, usePane } from "@/components/StudioLayout";
import ScenesPanel from "@/kinds/handdrawn/studio/ScenesPanel";
import Canvas from "@/kinds/handdrawn/studio/Canvas";
import Inspector from "@/kinds/handdrawn/studio/Inspector";
import Timeline from "@/kinds/handdrawn/studio/Timeline";

export type View = "edit" | "render" | "export";

// Trạng thái dự án đẩy trực tiếp từ máy chủ (Server-Sent Events)
function useProject(id: string) {
  const [project, setProject] = useState<Project | null>(null);
  const [lost, setLost] = useState(false);
  useEffect(() => {
    const es = new EventSource(`/api/projects/${id}/events`);
    es.onmessage = (e) => {
      setProject(JSON.parse(e.data));
      setLost(false);
    };
    es.onerror = () => setLost(true);
    return () => es.close();
  }, [id]);
  return { project, setProject, lost };
}

const viewOf = (p: Project): View => (p.status === "rendering" ? "render" : p.status === "done" ? "export" : "edit");

export default function Studio({
  id,
  config,
  onChange,
  onHome,
  onOpenSettings,
}: {
  id: string;
  config: Config | null;
  onChange: () => void;
  onHome: () => void;
  onOpenSettings: () => void;
}) {
  const { project: p, setProject, lost } = useProject(id);
  const [view, setView] = useState<View>("edit");
  const [pane, setPane, showStage] = usePane();
  useJobToasts(p, "cảnh");
  const [lastStatus, setLastStatus] = useState<string | null>(null);
  const [selected, setSelected] = useState(0);
  const [title, setTitle] = useState("");
  const [shots, setShots] = useState<Shot[]>([]);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);

  // trạng thái đổi (vd. dựng xong) thì chuyển sang khu vực tương ứng
  useEffect(() => {
    if (p && p.status !== lastStatus) {
      setLastStatus(p.status);
      setView(viewOf(p));
      onChange();
    }
  }, [p, lastStatus, onChange]);

  // bản mới từ máy chủ thay bản đang sửa nếu người dùng chưa đổi gì
  useEffect(() => {
    if (p?.storyboard && !dirty) {
      setShots(p.storyboard.shots);
      setTitle(p.storyboard.title);
    }
  }, [p?.storyboard, dirty]);

  useEffect(() => {
    if (selected >= shots.length && shots.length) setSelected(shots.length - 1);
  }, [shots.length, selected]);

  const tts: TtsChoice = p?.settings.tts ?? { provider: "edge", voice: p?.settings.voice ?? "vi-VN-NamMinhNeural", speed: 1 };
  const durations = useMemo(() => shots.map((s) => speechSec(s.voice_text, tts.speed) + 1.0), [shots, tts.speed]);
  const total = durations.reduce((a, b) => a + b, 0);

  const editShot = useCallback((i: number, patch: Partial<Shot>) => {
    setShots((prev) => prev.map((s, k) => (k === i ? { ...s, ...patch } : s)));
    setDirty(true);
  }, []);
  const moveShot = (i: number, d: -1 | 1) => {
    const j = i + d;
    if (j < 0 || j >= shots.length) return;
    setShots((prev) => {
      const next = [...prev];
      [next[i], next[j]] = [next[j], next[i]];
      return next;
    });
    setSelected(j);
    setDirty(true);
  };
  const removeShot = (i: number) => {
    setShots((prev) => prev.filter((_, k) => k !== i));
    setSelected((s) => Math.max(0, s > i ? s - 1 : Math.min(s, shots.length - 2)));
    setDirty(true);
  };
  const duplicateShot = (i: number) => {
    setShots((prev) => [...prev.slice(0, i + 1), structuredClone(prev[i]), ...prev.slice(i + 1)]);
    setSelected(i + 1);
    setDirty(true);
  };

  const run = async <T,>(fn: () => Promise<T>, okMsg?: string): Promise<T | null> => {
    setBusy(true);
    try {
      const r = await fn();
      if (okMsg) toast.success(okMsg);
      return r;
    } catch (e) {
      toast.error((e as Error).message);
      return null;
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    const np = await run(() => api.saveStoryboard(id, { title, shots }), "Đã lưu kịch bản");
    if (np) {
      setProject(np);
      setDirty(false);
    }
    return !!np;
  };
  const discard = () => {
    if (p?.storyboard) {
      setShots(p.storyboard.shots);
      setTitle(p.storyboard.title);
    }
    setDirty(false);
  };
  const [starting, setStarting] = useState(false);
  const startRender = async () => {
    setStarting(true);
    try {
      if (dirty && !(await save())) return;
      const np = await run(() => api.render(id));
      if (np) setProject(np);
    } finally {
      setStarting(false);
    }
  };
  const saveSettings = async (b: SettingsPatch) => {
    const np = await run(() => api.saveSettings(id, b), "Đã lưu cài đặt dự án");
    if (np) setProject(np);
  };
  /** Sửa hình cảnh đang chọn bằng Claude: chạy nền như sửa nhiều cảnh (thẻ "đang làm" phủ màn hình, báo khi xong). */
  const aiEditShot = async (instruction: string) => {
    if (dirty && !(await save())) return false;
    const np = await run(() => scriptApi.design<NonNullable<typeof p>>(id, { note: instruction, indices: [selected] }));
    if (np) setProject(np);
    return !!np;
  };
  /** Lưu sửa tay chưa lưu trước khi nhờ Claude (sửa hình / quay lại sửa lời). */
  const saveIfDirty = async () => !dirty || (await save());

  if (!p) {
    return (
      <div className="grid h-full place-items-center">
        <div className="h-1 w-40 overflow-hidden rounded-full bg-line">
          <div className="h-full w-1/3 animate-shimmer rounded-full bg-brand" />
        </div>
      </div>
    );
  }

  const st = STATUS[p.status];
  const rendering = p.status === "rendering";
  const pct = Math.round((p.render?.progress ?? 0) * 100);
  const hasVideo = p.status === "done" || !!p.render?.video;
  const videoUrl = fileUrl(p.id, "out/video.mp4", p.video_version ?? 0);
  // dựng lỗi: cảnh xong rồi được dùng lại, bấm dựng chỉ dựng các cảnh lỗi (và cảnh vừa sửa)
  const failedShots = p.status === "error" ? (p.render?.shots ?? []).filter((s) => s.status === "error").length : 0;
  const canEdit = !rendering && p.status !== "drafting";
  // bước 1 (chỉ lời): chưa có hình, hoặc người dùng quay lại sửa lời
  const scriptMode = p.status === "script" || (!p.storyboard && (p.status === "drafting" || p.status === "error") && !p.source);

  return (
    <div className="flex h-full flex-col">
      {/* thanh trên */}
      <StudioHeader
        onHome={onHome}
        title={
          <input
            value={title || p.title}
            onChange={(e) => {
              setTitle(e.target.value);
              setDirty(true);
            }}
            disabled={!canEdit || !p.storyboard || scriptMode}
            aria-label="Tên video"
            title={title || p.title}
            className={titleInputCls}
          />
        }
        badge={<Badge tone={st.tone}>{st.label}</Badge>}
        center={
          scriptMode ? null : (
            <Segmented<View>
              ariaLabel="Khu vực"
              value={view}
              onChange={setView}
              className="max-sm:hidden"
              options={[
                { value: "edit", label: <><PenLine className="size-3.5" /><HeaderLabel>Kịch bản</HeaderLabel></> },
                { value: "render", label: <><Film className="size-3.5" /><HeaderLabel>Dựng</HeaderLabel></>, disabled: !p.render },
                { value: "export", label: <><Download className="size-3.5" /><HeaderLabel>Xuất</HeaderLabel></>, disabled: !hasVideo },
              ]}
            />
          )
        }
        actions={
          <>
            <UsagePopover usage={p.usage} />
            {p.status === "drafting" && !scriptMode && <WorkingChip label={p.stage ?? "Claude đang làm…"} />}
            {scriptMode ? null : rendering ? (
              <>
                <span className="text-xs text-fg-2 tabular">
                  {p.render?.state === "finishing"
                    ? `Đang hoàn thiện · ${Math.round((p.render.finish_progress ?? 0) * 100)}%`
                    : p.render?.state === "joining"
                      ? "Đang ghép video…"
                      : `${pct}%${p.render?.eta ? ` · còn ${formatDuration(p.render.eta)}` : ""}`}
                </span>
                <Button variant="danger" size="sm" onClick={() => api.cancel(id)} title="Dừng dựng">
                  <Square className="fill-current" /> <HeaderLabel keep>Dừng</HeaderLabel>
                </Button>
              </>
            ) : (
              <>
                {p.storyboard && (
                  <DesignActions
                    projectId={id}
                    count={shots.length}
                    selected={selected}
                    unit="cảnh"
                    canReopen={!p.source}
                    disabled={busy || !canEdit}
                    beforeSubmit={saveIfDirty}
                    onProject={(np: Project) => {
                      setProject(np);
                      setDirty(false);
                    }}
                  />
                )}
                {view === "export" && hasVideo ? (
                  <Button variant="primary" size="sm" asChild>
                    <a href={videoUrl} download={`${(p.title || "video").replace(/[\\/:*?"<>|]/g, "")}.mp4`} title="Tải MP4">
                      <Download /> <HeaderLabel keep>Tải MP4</HeaderLabel>
                    </a>
                  </Button>
                ) : (
                  <Button variant="primary" size="sm" onClick={startRender} loading={starting} disabled={busy || !canEdit || shots.length === 0} title="Dựng video">
                    {hasVideo ? <RotateCcw /> : <Film />}
                    <HeaderLabel keep>{failedShots ? `Dựng lại ${failedShots} cảnh lỗi` : hasVideo ? "Dựng lại" : "Dựng video"}</HeaderLabel>
                  </Button>
                )}
              </>
            )}
          </>
        }
        progress={rendering && <Progress value={pct} className="absolute inset-x-0 -bottom-px h-0.5 rounded-none bg-transparent" label="Tiến độ dựng" />}
      />

      {lost && (
        <div className="border-b border-warn/30 bg-warn/10 px-4 py-1.5 text-xs text-warn">
          Mất kết nối tới app. Kiểm tra cửa sổ dòng lệnh của app còn chạy không.
        </div>
      )}

      {scriptMode ? (
        <ScriptStep
          project={p}
          unit="cảnh"
          onProject={(np) => {
            setProject(np);
            setDirty(false);
          }}
        />
      ) : (
      <div className="relative flex min-h-0 flex-1 flex-col">
      {/* Claude đang thiết kế lại / sửa hình: phủ thân studio, hình cũ vẫn thấy mờ bên dưới */}
      {p.status === "drafting" && <BusyOverlay project={p} unit="cảnh" />}
      {/* thân studio */}
      <StudioBody pane={pane} onPane={setPane} listLabel="Cảnh">
        <ScenesPanel
          project={p}
          shots={shots}
          durations={durations}
          total={total}
          selected={selected}
          onSelect={(i) => {
            setSelected(i);
            showStage();
          }}
          dirty={dirty}
          view={view}
        />
        <Canvas project={p} view={view} selected={selected} count={shots.length} dirty={dirty} onSelect={setSelected} videoUrl={videoUrl} />
        <Inspector
          project={p}
          config={config}
          view={view}
          shot={shots[selected]}
          index={selected}
          count={shots.length}
          canEdit={canEdit}
          dirty={dirty}
          busy={busy}
          tts={tts}
          onEdit={(patch) => editShot(selected, patch)}
          onMove={(d) => moveShot(selected, d)}
          onRemove={() => removeShot(selected)}
          onDuplicate={() => duplicateShot(selected)}
          onSave={save}
          onDiscard={discard}
          onSettings={saveSettings}
          onOpenSettings={onOpenSettings}
          videoUrl={videoUrl}
          onAiEdit={aiEditShot}
        />
      </StudioBody>

      <Timeline project={p} durations={durations} total={total} selected={selected} onSelect={setSelected} />
      </div>
      )}
    </div>
  );
}

