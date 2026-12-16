import { campusDestination } from './campus.mjs';

// Only a fixed, operator-selected campus address is allowed. Never infer it from a QR parameter.
const origin = document.querySelector('meta[name="lums-campus"]')?.content;
const title = document.querySelector('#status-title');
const detail = document.querySelector('#status-detail');
const action = document.querySelector('#continue');
const status = document.querySelector('.status');
document.querySelector('#retry').hidden = true;
document.querySelector('#connection').setAttribute('aria-busy','false');
try {
  const destination = campusDestination(origin, location.search);
  const student = new URLSearchParams(location.search).has('token');
  document.querySelector('#context').textContent = student ? 'ลงชื่อเข้าใช้ห้องปฏิบัติการ' : 'สำหรับอาจารย์และผู้ดูแลระบบ';
  title.textContent = 'กำลังเปิด LUMS ภายในมหาวิทยาลัย';
  detail.textContent = 'กรุณาใช้ Wi-Fi มหาวิทยาลัยหรือ VPN ของมหาวิทยาลัย หากหน้าเว็บไม่เปิด ให้ตรวจเครือข่ายแล้วลองอีกครั้ง';
  action.textContent = student ? 'เปิดหน้าลงชื่อ' : 'เข้าสู่ระบบ';
  action.href = destination;
  action.hidden = false;
  document.querySelector('.actions').hidden = false;
  status.dataset.state = 'ready';
  location.replace(destination);
} catch {
  title.textContent = 'ไม่สามารถเปิดลิงก์ได้';
  detail.textContent = 'กรุณาสแกน QR อีกครั้ง หรือติดต่อผู้ดูแลห้องเพื่อตรวจสอบลิงก์';
  status.dataset.state = 'error';
}
