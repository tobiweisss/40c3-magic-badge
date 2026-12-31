/* The server's interface for the web app (badge_magic/studio/server.py). Every request goes through here.
 * A request that fails throws: a ServerError if the server answered with an error, any other error if
 * it could not be reached or its answer could not be read. */

/** The server answered with an error. `message` is the server's explanation; `data` its whole answer. */
export class ServerError extends Error {
  constructor(message, data) {
    super(message);
    this.data = data;
  }
}

async function call(path, body) {
  const options = body === undefined ? undefined : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)};
  const res = await fetch(path, options);
  const data = await res.json();
  if (!res.ok) throw new ServerError(typeof data?.detail === 'string' ? data.detail : res.statusText, data);
  return data;
}

/** Names, options, limits and defaults of the editor (catalogue.py). */
export const info = () => call('/api/info');
/** The show compiled: frames as rows of '0'/'1', block spans, badge messages, bytes and problems (compile.py). */
export const render = show => call('/api/render', {show});
/** For each entry of the block picker, its frames between two pictures (rows), or without them on its own. */
export const previews = between => call('/api/previews', between);
/** A random start picture for Game of Life: {rows, seed}. */
export const randomPicture = (density, seed) => call('/api/random-picture', {density, seed});
/** A text as a picture: {rows}. */
export const textImage = text => call('/api/text-image', {text});
/** The ready-made shows: [{name, description, show, frames}]. */
export const readyMade = () => call('/api/ready-made');
/** A show file (its JSON) as the editor opens it: {version, ledColor, show}. */
export const openFile = file => call('/api/open', {file});
/** Badges in reach: {usb, bluetooth: [{address, name, rssi}], bluetoothError}. */
export const scan = () => call('/api/scan');

/** The socket for an upload; see server.ws_upload for its messages and uploader.py for its events. */
export function uploadSocket() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  return new WebSocket(`${proto}://${location.host}/api/ws`);
}
