/*
 * Chỉ nhúng khi transition_style = "shader:<tên>": gắn chuyển cảnh WebGL của
 * @hyperframes/shader-transitions vào timeline "finish" mà timeline.js đã dựng.
 * Lưu ý: chỉ đường xuất mp4 của HyperFrames mới trộn shader (cần ffprobe thật).
 */
(function () {
  "use strict";
  var C = window.__FIN;
  HyperShader.init({
    bgColor: C.paper,
    accentColor: C.accent,
    scenes: C.scenes,
    transitions: C.transitions,
    timeline: window.__timelines["finish"],
    compositionId: "finish",
  });
})();
