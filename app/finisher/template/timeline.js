/*
 * Dựng timeline GSAP cho composition hoàn thiện (intro / chuyển cảnh / outro).
 * Cấu hình do finish.mjs ghi vào window.__FIN. Mọi chuyển động đều nằm trên MỘT timeline
 * dừng sẵn (paused) để HyperFrames tua tới từng khung một cách tất định.
 */
(function () {
  "use strict";
  var C = window.__FIN;
  var tl = gsap.timeline({ paused: true });

  // Viết chữ bằng bút chì: chữ hiện dần từ trái sang phải, bút chạy theo mép chữ.
  function writeLine(line, t0, dur) {
    var ink = line.querySelector(".ink");
    var pencil = line.querySelector(".pencil");
    tl.fromTo(ink, { clipPath: "inset(-30% 101% -30% -4%)" },
      { clipPath: "inset(-30% -4% -30% -4%)", duration: dur, ease: "none" }, t0);
    if (pencil) {
      tl.set(pencil, { opacity: 1 }, t0);
      // .pencil rộng bằng dòng chữ => xPercent 0 -> 100 đưa bút từ mép trái tới mép phải
      tl.fromTo(pencil, { xPercent: 0 }, { xPercent: 100, duration: dur, ease: "none" }, t0);
      // bút nảy nhẹ lên xuống như đang viết từng chữ
      var hops = Math.max(2, Math.round(dur / 0.07));
      var tip = pencil.querySelector("svg");
      tl.fromTo(tip, { y: 0 }, { y: -7, duration: dur / hops, ease: "sine.inOut",
        repeat: hops - 1, yoyo: true }, t0);
      tl.set(pencil, { opacity: 0 }, t0 + dur);       // ẩn ngay để không trùng bút của dòng sau
    }
  }

  // Viết lần lượt các dòng, thời lượng mỗi dòng tỉ lệ với số ký tự.
  function writeLines(lines, t0, t1) {
    var total = 0, i;
    for (i = 0; i < lines.length; i++) total += Math.max(4, lines[i].textContent.length);
    var t = t0;
    for (i = 0; i < lines.length; i++) {
      var d = (t1 - t0) * Math.max(4, lines[i].textContent.length) / total;
      writeLine(lines[i], t, d);
      t += d;
    }
  }

  // Nét vẽ tay (underline, mũi tên): dùng pathLength=1 nên dash 1 -> 0 là vẽ từ đầu tới cuối.
  function drawPath(path, t0, dur) {
    tl.fromTo(path, { strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: dur, ease: "power1.inOut" }, t0);
  }

  // ----- Intro
  if (C.intro) {
    var intro = document.getElementById(C.intro.id);
    var I = C.intro;
    var hdr = intro.querySelector(".header span");
    if (hdr) {
      tl.fromTo(hdr, { clipPath: "inset(-40% 101% -60% -2%)" },
        { clipPath: "inset(-40% -2% -60% -2%)", duration: I.headerDur, ease: "power1.out" }, I.start);
    }
    writeLines(intro.querySelectorAll(".title .line"), I.start + I.writeFrom, I.start + I.writeTo);
    var ul = intro.querySelector(".underline path");
    if (ul) drawPath(ul, I.start + I.writeTo, I.underlineDur);
    if (I.fadeOutAt != null) {
      // không có chuyển cảnh: chữ mờ dần về nền giấy giống cuối mỗi cảnh (header giữ nguyên)
      tl.to(intro.querySelector(".card"), { opacity: 0, duration: I.end - I.fadeOutAt, ease: "power1.in" },
        I.fadeOutAt);
    }
  }

  // ----- Outro
  if (C.outro) {
    var outro = document.getElementById(C.outro.id);
    var O = C.outro;
    writeLines(outro.querySelectorAll(".cta .line"), O.contentAt, O.contentAt + O.writeDur);
    var ap = outro.querySelectorAll(".arrow path");
    if (ap[0]) drawPath(ap[0], O.contentAt + O.writeDur + 0.05, O.arrowDur);
    if (ap[1]) drawPath(ap[1], O.contentAt + O.writeDur + 0.05 + O.arrowDur, 0.12);
  }

  // ----- Ảnh tĩnh của cảnh: khung đầu, rồi đổi sang khung cuối trước khi chuyển đi
  (C.stills || []).forEach(function (s) {
    var last = document.querySelector("#" + s.id + " img.last");
    if (last && s.swapAt != null) {
      tl.set(last, { opacity: 1 }, s.swapAt);       // ban đầu ẩn bằng CSS
    }
  });

  // Đảm bảo timeline dài đúng bằng composition.
  tl.to({ v: 0 }, { v: 1, duration: C.duration, ease: "none" }, 0);

  if (C.mode === "chain" && C.style === "shader") {
    // Chuyển cảnh bằng shader WebGL: xem template/shader-init.js (chỉ nhúng khi dùng, vì
    // HyperFrames thấy lời gọi shader trong script nội tuyến sẽ tự giảm số worker render).
  } else if (C.mode === "chain") {
    // Chuyển cảnh bằng CSS/GSAP. Cảnh sau nằm trên cảnh trước (thứ tự DOM).
    //   wipe: một dải mép giấy mềm quét từ trái sang phải, nét vẽ cũ bị "lau" đi, trang mới hiện ra.
    //         Header giống hệt ở hai cảnh nên đứng yên tuyệt đối.
    //   fade: hoà tan đơn giản.
    var edge = document.getElementById("wipe-edge");
    C.scenes.forEach(function (id, i) {
      gsap.set("#" + id, { opacity: i === 0 ? 1 : 0 });   // trạng thái đầu, ngoài timeline
    });
    C.transitions.forEach(function (t, i) {
      var a = document.getElementById(C.scenes[i]);
      var b = document.getElementById(C.scenes[i + 1]);
      tl.set(b, { opacity: 1 }, t.time);
      if (C.style === "fade") {
        tl.fromTo(b, { opacity: 0 }, { opacity: 1, duration: t.duration, ease: "sine.inOut" }, t.time);
      } else {
        tl.fromTo(b, { "--w": "-20%" }, { "--w": "120%", duration: t.duration, ease: "sine.inOut" }, t.time);
        if (edge) {
          tl.set(edge, { opacity: 1 }, t.time);
          // tâm dải mép giấy đi theo mép mặt nạ (khoảng --w - 8%)
          tl.fromTo(edge, { xPercent: -50, x: -0.28 * C.width }, { xPercent: -50, x: 1.12 * C.width,
            duration: t.duration, ease: "sine.inOut" }, t.time);
          tl.set(edge, { opacity: 0 }, t.time + t.duration);
        }
      }
      tl.set(a, { opacity: 0 }, t.time + t.duration);
    });
  } else {
    // Không chuyển cảnh: cảnh nào hiện trong khoảng [start, end) của nó, cắt thẳng.
    (C.windows || []).forEach(function (w) {
      var el = document.getElementById(w.id);
      gsap.set(el, { opacity: w.start <= 0 ? 1 : 0 });
      if (w.start > 0) tl.set(el, { opacity: 1 }, w.start);
      tl.set(el, { opacity: 0 }, w.end);
    });
  }

  window.__timelines = window.__timelines || {};
  window.__timelines["finish"] = tl;
})();
