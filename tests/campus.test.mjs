import { test } from 'node:test';
import assert from 'node:assert/strict';
import { campusDestination } from '../pages/campus.mjs';
const base = 'https://10.0.0.1:8086';
const id = 'b'.repeat(32);
test('campus link only forwards the expected locator', () => {
  assert.equal(campusDestination(base, ''), base+'/');
  for (const [page, token] of [['student-checkin',id],['room-checkin','room-'+id],['room-checkin',id]]) {
    const link = '?page='+page+'&token='+token;
    assert.equal(campusDestination(base, link+'&next=https://other.invalid&name=hidden'),base+'/'+link);
  }
});
test('invalid QR does not redirect', () => {
  for (const q of ['?page=room-checkin','?page=login&token='+id,'?page=room-checkin&token='+id+'&token='+id]) {
    assert.throws(()=>campusDestination(base,q));
  }
});
test('reject external hosts, fragments, credentials and alternate ports', () => {
  for(const s of ['http://10.0.0.1:8086','https://example.org:8086','https://a@10.0.0.1:8086',
      base+'/redirect',base+'#f',base+'?destination=x','https://10.0.0.1:8088']) {
    assert.throws(()=>campusDestination(s,''));
  }
});
