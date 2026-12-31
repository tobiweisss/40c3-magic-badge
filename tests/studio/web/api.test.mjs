// Tests of the web app's server client (src/badge_magic/studio/web/api.js), against a fake fetch.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import * as api from '../../../src/badge_magic/studio/web/api.js';

/** Answer every request with `status` and `data`, and remember the requests. */
function serve(status, data, statusText = '') {
  const requests = [];
  globalThis.fetch = async (path, options) => {
    requests.push({path, method: options?.method || 'GET', body: options?.body && JSON.parse(options.body)});
    return {ok: status < 400, status, statusText, json: async () => data};
  };
  return requests;
}

test('requests carry their settings as JSON', async () => {
  const requests = serve(200, {rows: [], seed: 7});
  assert.deepEqual(await api.randomPicture(0.3, ''), {rows: [], seed: 7});
  await api.render({speed: 6});
  await api.info();
  assert.deepEqual(requests, [
    {path: '/api/random-picture', method: 'POST', body: {density: 0.3, seed: ''}},
    {path: '/api/render', method: 'POST', body: {show: {speed: 6}}},
    {path: '/api/info', method: 'GET', body: undefined},
  ]);
});

test("an error answer throws the server's explanation and keeps the whole answer", async () => {
  serve(400, {detail: 'block 2: unknown motion', lengths: [3]});
  const err = await api.render({}).then(() => null, e => e);
  assert.ok(err instanceof api.ServerError);
  assert.equal(err.message, 'block 2: unknown motion');
  assert.deepEqual(err.data.lengths, [3]);
});

test('an error without an explanation in words says what the server said', async () => {
  serve(422, {detail: [{msg: 'field required'}]}, 'Unprocessable Content');
  await assert.rejects(api.textImage('HI'), {name: 'Error', message: 'Unprocessable Content'});
});

test('a server out of reach is not a ServerError', async () => {
  globalThis.fetch = async () => { throw new TypeError('Failed to fetch'); };
  const err = await api.scan().then(() => null, e => e);
  assert.ok(!(err instanceof api.ServerError));
  assert.equal(err.message, 'Failed to fetch');
});
