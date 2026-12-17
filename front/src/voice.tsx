import { useEffect, useRef, useState } from "react";
import { Mic, Square, AudioLines } from "lucide-react";

// Replace the current take as Whisper revises it. Never append overlapping hypotheses.
export function Voice({
  token,
  lock,
  done,
  disabled,
  initial,
}: {
  token: string;
  lock: (v: boolean) => void;
  done: (text: string) => void;
  disabled: boolean;
  initial: string;
}) {
  const [phase, set] = useState(""),
    [error, fail] = useState("");
  const cleanup = useRef(() => {}),
    stop = useRef(() => {});
  useEffect(() => () => cleanup.current(), []);
  async function start() {
    lock(true);
    set("正在打开麦克风");
    fail("");
    let stream: MediaStream | undefined, timer: number | undefined;
    const abort = new AbortController();
    cleanup.current = () => {
      abort.abort();
      clearTimeout(timer);
      stream?.getTracks().forEach((t) => t.stop());
    };
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (abort.signal.aborted) {
        cleanup.current();
        return;
      }
      const r = new MediaRecorder(stream, { audioBitsPerSecond: 64000 });
      const chunks: Blob[] = [];
      let pending = false,
        final = false,
        latest = "";
      async function update() {
        if (pending || abort.signal.aborted) return;
        pending = true;
        const last = final;
        try {
          const response = await fetch("/v1/asr", {
            method: "POST",
            body: new Blob(chunks, { type: r.mimeType }),
            headers: {
              Authorization: "Bearer " + token,
              "X-Trace-Id": crypto.randomUUID(),
            },
            signal: AbortSignal.any([
              abort.signal,
              AbortSignal.timeout(145000),
            ]),
          });
          if (!response.ok) throw Error();
          const { text } = await response.json();
          if (abort.signal.aborted) return;
          if (text) {
            latest = text;
            done(initial + text);
            fail("");
          } else if (last)
            fail(
              latest ? "已保留上一版字幕，请核对。" : "未识别到语音，请重试。",
            );
        } catch {
          if (!abort.signal.aborted)
            fail(
              last
                ? "转写失败，请重试。"
                : "暂未获取字幕，正在重试…",
            );
        } finally {
          pending = false;
          if (!abort.signal.aborted) {
            if (last) {
              lock(false);
              set("");
            } else if (final) void update();
          }
        }
      }
      r.ondataavailable = (e) => {
        if (e.data.size) {
          chunks.push(e.data);
          if (r.state === "recording") void update();
        }
      };
      r.onstop = () => {
        clearTimeout(timer);
        stream?.getTracks().forEach((t) => t.stop());
        if (abort.signal.aborted) return;
        set("正在核对字幕");
        final = true;
        void update();
      };
      stop.current = () => {
        if (r.state === "recording") {
          set("正在核对字幕");
          r.stop();
        }
      };
      r.start(2200);
      set("倾听中");
      timer = window.setTimeout(stop.current, 120000);
    } catch {
      cleanup.current();
      lock(false);
      set("");
      fail("请允许使用麦克风。");
    }
  }
  const active = phase === "倾听中";
  return (
    <>
      <button
        type="button"
        className={"orb " + (active ? "listening" : "")}
        disabled={disabled || (!active && !!phase)}
        onClick={active ? stop.current : start}
        aria-label={active ? "停止录音" : "语音输入"}
      >
        <AudioLines size={56} />
      </button>
      <button
        className="voiceAction"
        disabled={disabled || (!active && !!phase)}
        onClick={active ? stop.current : start}
      >
        {active ? <Square size={16} /> : <Mic size={18} />}
        {active ? "倾听中 · 点击停止" : phase || "点击说话"}
      </button>
      {error && <small role="alert">{error}</small>}
    </>
  );
}
