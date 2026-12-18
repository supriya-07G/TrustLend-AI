const fs = require("node:fs"),
  assert = require("node:assert/strict"),
  e = require("ethers"),
  solc = require("solc");
async function run() {
  const output = JSON.parse(
    solc.compile(
      JSON.stringify({
        language: "Solidity",
        sources: {
          "Lending.sol": { content: fs.readFileSync("Lending.sol", "utf8") },
        },
        settings: {
          outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } },
        },
      }),
    ),
  );
  if (!output.contracts) throw Error(JSON.stringify(output.errors));
  const { abi, evm } = output.contracts["Lending.sol"].Lending;
  const rpc = new e.JsonRpcProvider("http://127.0.0.1:8545");
  assert.equal((await rpc.getNetwork()).chainId, 31337n);
  const c = await new e.ContractFactory(
    abi,
    evm.bytecode.object,
    await rpc.getSigner(0),
  ).deploy();
  await c.waitForDeployment();
  console.log("Lending", c.target, c.deploymentTransaction().hash);
  if (!process.argv.includes("--test"))
    return fs.writeFileSync(
      "deployment.local.json",
      JSON.stringify({ abi, address: c.target }),
    );
  const b = c.connect(await rpc.getSigner(1)),
    id = e.id("loan"),
    p = e.id("reference");
  async function send(tx) {
    console.log((await (await tx).wait()).hash);
  }
  const other = c.connect(await rpc.getSigner(2));
  await assert.rejects(b.applyFor.staticCall(id, 0, p), /invalid application/);
  await assert.rejects(b.applyFor.staticCall(id, 500, e.ZeroHash), /missing reference/);
  await assert.rejects(c.applyFor.staticCall(id, 500, p), /invalid application/);
  await send(b.applyFor(id, 500, p));
  await assert.rejects(c.advance(id, 7, p), /invalid transition/);
  await assert.rejects(other.applyFor.staticCall(id, 500, p), /invalid application/);
  await assert.rejects(other.document.staticCall(id, p), /document locked/);
  await assert.rejects(c.advance.staticCall(id, 2, p), /invalid transition/);
  await send(b.document(id, p));
  await send(c.advance(id, 2, p));
  await assert.rejects(b.advance(id, 3, p), /wrong role/);
  await assert.rejects(b.document.staticCall(id, p), /document locked/);
  for (const stage of [3, 5, 6, 7])
    await send((stage === 5 ? b : c).advance(id, stage, p));
  await assert.rejects(c.advance.staticCall(id, 7, p), /invalid transition/);
  await assert.rejects(b.repay(id, 501, p), /invalid payment/);
  await assert.rejects(other.repay.staticCall(id, 1, p), /inactive/);
  await assert.rejects(b.repay.staticCall(id, 0, p), /invalid payment/);
  await assert.rejects(b.repay.staticCall(id, 100, e.ZeroHash), /missing reference/);
  await send(b.repay(id, 100, p));
  assert.equal((await c.loans(id)).balance, 400n);
  await send(b.repay(id, 400, p));
  assert.equal((await c.loans(id)).stage, 8n);
  assert.equal((await c.loans(id)).balance, 0n);
  await assert.rejects(b.repay.staticCall(id, 1, p), /inactive/);
  const rejected = e.id("rejected");
  await send(b.applyFor(rejected, 100, p));
  await send(b.document(rejected, p));
  await send(c.advance(rejected, 2, p));
  await send(c.advance(rejected, 4, p));
  assert.equal((await c.loans(rejected)).stage, 4n);
  await assert.rejects(b.advance.staticCall(rejected, 5, p), /invalid transition/);
  console.log(
    "PASS rejection, document locking, references lifecycle, early release, unauthorized approval, duplicate release, excess payment, closure",
  );
}
run().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
