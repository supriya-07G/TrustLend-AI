import { unixfs } from "@helia/unixfs";
import { FsBlockstore } from "blockstore-fs";
import { CID } from "multiformats/cid";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { buffer } from "node:stream/consumers";
const blocksDir = fileURLToPath(new URL("./blocks", import.meta.url));
mkdirSync(blocksDir, { recursive: true });
const store = new FsBlockstore(blocksDir);
await store.open();
const fs = unixfs({ blockstore: store });
if (process.argv[2]) {
  for await (const chunk of fs.cat(CID.parse(process.argv[2])))
    process.stdout.write(chunk);
} else console.log((await fs.addBytes(await buffer(process.stdin))).toString());
await store.close();
