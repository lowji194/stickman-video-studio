<?php
declare(strict_types=1);
header('Cache-Control: no-store, private');
header('X-Content-Type-Options: nosniff');
header('X-Robots-Tag: noindex, nofollow');
header("Content-Security-Policy: default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'");
session_name('ajx_portal');
session_set_cookie_params(['lifetime'=>0,'path'=>'/ajx/','secure'=>true,'httponly'=>true,'samesite'=>'Strict']);
session_start();
require_once dirname(__DIR__).'/auth-common.php';
$logged=ajxRememberValid((string)($_COOKIE['__Secure-ajx_remember']??''))?ajxSharedSession('authenticated'):(!empty($_SESSION['authenticated'])&&(int)($_SESSION['expires']??0)>time());
if(!$logged){
 if(isset($_GET['status'])){http_response_code(401);header('Content-Type: application/json');echo '{"error":"login required"}';exit;}
 header('Location: /ajx/?next=%2Fajx%2Fstickman%2F',true,303);exit;
}
session_write_close();
if(isset($_GET['status'])){
 header('Content-Type: application/json; charset=utf-8');
 $file='/www/wwwroot/theloi.io.vn/.dashboard-private/stickman-workflow/status.json';
 if(!is_readable($file)){http_response_code(503);echo '{"error":"workflow unavailable"}';exit;}
 readfile($file);exit;
}
?><!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Stickman · Bóc trần cạm bẫy</title><link rel="stylesheet" href="style.css"></head>
<body><main><nav><a href="/ajx/">← AJX</a><span id="updated">Đang tải dữ liệu</span></nav><header><p class="eyebrow">STICKMAN WORKFLOW</p><h1>Bóc trần cạm bẫy cuộc sống</h1><p>Giọng Kể Chuyện Thời Sự · SaydiVoice 0,95× · 60 FPS</p></header>
<section id="metrics" class="metrics"></section>
<section class="panel"><div class="heading"><h2>Kênh nguồn</h2><button id="refresh">Làm mới</button></div><div id="sources" class="sources"></div></section>
<section class="panel"><div class="heading"><h2>Hàng đợi biên tập</h2><select id="filter"><option value="">Tất cả trạng thái</option><option value="research">Chờ nghiên cứu</option><option value="script_review">Chờ duyệt kịch bản</option><option value="approved">Chờ dựng</option><option value="rendering">Đang dựng</option><option value="render_failed">Lỗi dựng</option><option value="video_review">Chờ duyệt video</option><option value="ready_to_publish">Sẵn sàng đăng</option><option value="published">Đã đăng</option></select></div><div id="jobs" class="jobs"></div></section>
<footer>Dashboard chỉ đọc · Không tự đăng Facebook hoặc YouTube. Biên tập và thao tác hàng đợi qua worker được ủy quyền.</footer></main><script src="app.js" defer></script></body></html>
