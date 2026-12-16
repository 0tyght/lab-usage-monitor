import { classQuery } from './gateway-core.mjs';

export function campusDestination(origin, search) {
  const target = new URL(origin);
  if (target.origin !== origin || target.protocol !== 'https:' || target.port !== '8086'
      || !/^10\.\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(target.hostname)) throw Error('origin');
  return target.origin + '/' + classQuery(search);
}
