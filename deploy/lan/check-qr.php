<?php
declare(strict_types=1);
// Run in an isolated QA container with a disposable SQLite copy and pinned certificate.
if (PHP_SAPI !== 'cli' || getenv('LUMS_QR_REHEARSAL') !== '1') exit(2);
$ctx = stream_context_create(['ssl'=>[
    'cafile'=>'/run/lums-tls/lan.crt', 'verify_peer'=>true, 'verify_peer_name'=>true
], 'http'=>['follow_location'=>0,'timeout'=>8]]);
$db = new PDO('sqlite:/var/www/html/storage/lums.sqlite');
$db->exec('PRAGMA query_only=ON');
$counts = static fn() => $db->query('SELECT (SELECT count(*) FROM attendance_records), (SELECT count(*) FROM room_visits)')->fetch(PDO::FETCH_NUM);
$before = $counts();
foreach (['rooms'=>['room-checkin','room-flow__header'], 'class_sessions'=>['student-checkin','attendance-title']] as $table=>[$page,$marker]) {
    $list = $db->query("SELECT qr_token FROM $table ORDER BY id")->fetchAll(PDO::FETCH_COLUMN);
    $valid = 0;
    foreach ($list as $token) {
        $html = @file_get_contents('https://127.0.0.1/?page='.$page.'&token='.rawurlencode($token),false,$ctx);
        if ($html !== false && str_contains($html,$marker) && !str_contains($html,'circle-alert')) ++$valid;
    }
    echo $table.' valid '.$valid.' of '.count($list).PHP_EOL;
    if (!$valid || $valid !== count($list)) exit(3);
}
if ($before !== $counts()) exit(4);
echo 'Attendance and visit counts unchanged'.PHP_EOL;
