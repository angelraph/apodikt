// Replays a break exactly as a validator does (see apodikt/check_broken.py):
// a fresh Ethereum machine, the real contract, then each transaction in turn.
import { createBlock } from "@ethereumjs/block";
import { Common, Hardfork, Mainnet } from "@ethereumjs/common";
import { createEVM } from "@ethereumjs/evm";
import { SimpleStateManager } from "@ethereumjs/statemanager";
import { Account, bytesToHex, createAddressFromString, hexToBytes } from "@ethereumjs/util";
import { keccak_256 } from "@noble/hashes/sha3.js";

export type Trace = { constructor_args?: string; deploy_value?: number; steps: { from: string; data?: string; value?: number; wait?: number; to?: string; deploy?: string; at?: string }[] };
export type Row = { index: number; ok: boolean; broke: boolean; gas: string };
const PANIC = "0x4e487b71" + "1".padStart(64, "0");
const TARGET = createAddressFromString("0x" + "aa".repeat(20));
const DEPLOYER = "0x" + "d0".repeat(20);
const GAS = 30_000_000n;
const word = (n: bigint) => hexToBytes(`0x${n.toString(16).padStart(64, "0")}`);

export async function replay(bytecode: string, trace: Trace, skip: number[], onRow: (r: Row) => void) {
  const common = new Common({ chain: Mainnet, hardfork: Hardfork.Cancun });
  const state = new SimpleStateManager({ common });
  const evm = await createEVM({ common, stateManager: state, allowUnlimitedContractSize: true });
  let time = 1_800_000_000n, number = 20_000_000n, left = GAS;

  async function run(from: string, to: any, data: string, value: bigint, create: boolean) {
    const caller = createAddressFromString(from);
    const block = createBlock({ header: { number, timestamp: time, gasLimit: GAS, coinbase: "0x" + "cb".repeat(20), baseFeePerGas: 0n, mixHash: keccak_256(word(number)) } } as any, { common, skipConsensusFormatValidation: true } as any);
    const account = (await state.getAccount(caller)) ?? new Account();
    account.nonce += 1n; account.balance += value;
    await state.putAccount(caller, account);
    if (create) await state.putAccount(to, Object.assign((await state.getAccount(to)) ?? new Account(), { nonce: 1n }));
    // The target's own assert, on its own storage. A failure passed up from other code does not count.
    const stack: { own: boolean; borrowed: boolean }[] = [];
    let broke = false;
    const before = (m: any, next?: () => void) => {
      stack.push({ own: m.to?.equals(TARGET) && (m.codeAddress ?? m.to).equals(TARGET), borrowed: false }); next?.();
    };
    const after = (r: any, next?: () => void) => {
      const f = stack.pop()!;
      const panic = !!r.execResult.exceptionError && bytesToHex(r.execResult.returnValue) === PANIC;
      if (panic && f.own && !f.borrowed) broke = true;
      if (panic && !f.own && stack.length) stack[stack.length - 1].borrowed = true;
      next?.();
    };
    evm.events!.on("beforeMessage", before);
    evm.events!.on("afterMessage", after);
    const raw = hexToBytes(data as `0x${string}`);
    const result = await evm.runCall({ caller, origin: caller, to, value, gasLimit: left, gasPrice: 0n, block, ...(create ? { code: raw } : { data: raw }) } as any);
    evm.events!.removeListener("beforeMessage", before);
    evm.events!.removeListener("afterMessage", after);
    const failed = !!result.execResult.exceptionError;
    left -= result.execResult.executionGasUsed;
    if (create && !failed) await state.putCode(to, result.execResult.returnValue);
    await evm.journal.cleanup();
    evm.transientStorage.clear();
    return { ok: !failed, broke, gas: result.execResult.executionGasUsed.toString() };
  }

  const made = await run(DEPLOYER, TARGET, bytecode + (trace.constructor_args ?? "0x").slice(2), BigInt(trace.deploy_value ?? 0), true);
  onRow({ index: -1, ...made });
  if (made.broke) return { broken: true, at: -1 };
  if (!made.ok) return { broken: false, at: -1 };
  for (const [index, s] of trace.steps.entries()) {
    if (skip.includes(index)) continue;
    time += BigInt(s.wait ?? 0); number += 1n;
    const create = !!s.deploy;
    const to = create ? createAddressFromString(s.at!) : s.to ? createAddressFromString(s.to) : TARGET;
    const r = await run(s.from, to, (create ? s.deploy : s.data) ?? "0x", BigInt(s.value ?? 0), create);
    onRow({ index, ...r });
    if (r.broke) return { broken: true, at: index };
  }
  return { broken: false, at: null };
}
