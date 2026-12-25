'use strict';

const test = require('node:test');
const assert = require('node:assert');
const { addressToUrl, terminalFonts } = require('../lib');

test('地址补全', () => {
  for (const [typed, url] of [
    ['192.168.1.20', 'http://192.168.1.20:8822/'], [' mybox ', 'http://mybox:8822/'], ['mybox:9000', 'http://mybox:9000/'], ['mybox:80', 'http://mybox/'],
    ['mybox.tail1.ts.net', 'https://mybox.tail1.ts.net/'], ['mybox.tail1.ts.net:8822', 'http://mybox.tail1.ts.net:8822/'],
    ['https://10.0.0.5:8822/some/page?x=1', 'https://10.0.0.5:8822/'], ['http://mybox', 'http://mybox/'], ['[::1]', 'http://[::1]:8822/'],
  ]) assert.equal(addressToUrl(typed), url, typed);
});

test('看不懂的地址不去连', () => {
  for (const typed of ['', '  ', 'file:///etc/passwd', 'javascript:alert(1)', 'ftp://x', 'a b', 'http://', 'user:pass@host']) assert.equal(addressToUrl(typed), '', typed);
});

test('没有 Mac 终端字体的机器上不出错', () => assert.deepEqual(terminalFonts('/nonexistent'), []));
