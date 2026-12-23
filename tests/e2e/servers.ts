/** The same application in each way it can be run. */

const server = (port: number, mode: string) => ({ port, mode, url: `http://127.0.0.1:${port}` });

export const SERVERS = {
  local: server(8011, "local"),
  token: server(8012, "token"),
  readOnly: server(8013, "read-only"),
  guest: server(8014, "guest"),
};

/** The front page as GitHub Pages serves it. */
export const FRONT = "http://127.0.0.1:8015/cargogap/";
