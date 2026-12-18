import { unixfs } from "@helia/unixfs";
import { FsBlockstore } from "blockstore-fs";
import { CID } from "multiformats/cid";
import { fileURLToPath } from "node:url";
import { buffer } from "node:stream/consumers";
const store = new FsBlockstore(
  fileURLToPath(new URL("./blocks", import.meta.url)),
);
await store.open();
const fs = unixfs({ blockstore: store });
if (process.argv[2]) {
  for await (const chunk of fs.cat(CID.parse(process.argv[2])))
    process.stdout.write(chunk);
} else console.log((await fs.addBytes(await buffer(process.stdin))).toString());
await store.close();
