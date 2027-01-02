export const id = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export const faq: { name: string; items: { q: string; a: string[] }[] }[] = [
  {
    name: "The basics",
    items: [
      { q: "What does Apodikt do?", a: ["You give it a smart contract and one rule the contract must never break. It returns either a proof that the rule always holds, or the exact transactions that break it."] },
      { q: "Do I need to know crypto to follow this site?", a: ["No. Start with <a href='/start'>New here</a>, which explains the idea with an everyday example. The <a href='/glossary'>glossary</a> covers every technical word we use."] },
      { q: "Do I need a wallet or an account?", a: ["No. Everything on this site is open. You can send in a contract, replay a break and download the evidence without signing in to anything."] },
      { q: "Can I use it now?", a: ["The checker, the command-line tool and the results on this site are real and work today. The Bittensor subnet runs on testnet as number 790. We operate both validators and every miner except two, on a server that stays on. <a href='/roadmap'>Status and roadmap</a> lists exactly what is and is not running."] },
      { q: "What does it cost?", a: ["Checking a contract yourself with the open-source tool is free. Sending a contract to the subnet is free too. There is no paid product yet and no token to buy. <a href='/pitch'>The pitch</a> shows the prices we have in mind."] },
    ],
  },
  {
    name: "Answers and trust",
    items: [
      { q: "What does “proven” mean here?", a: ["The rule stays true after every possible sequence of transactions, with any inputs, from any sender. This is checked in the Solidity compiler’s own mathematical model of the contract.", "A model is not the real machine, so we also run the contract on a real Ethereum virtual machine and compare. That comparison can catch a wrong proof. It cannot rule out every difference."] },
      { q: "Does a proof mean the contract is safe?", a: ["No. It means that one rule holds. A contract can keep a rule about its token supply and still have a different problem that the rule does not mention. Good rules matter as much as good proofs."] },
      { q: "What does “broken” mean?", a: ["Someone supplied a list of transactions, and running them on a fresh Ethereum virtual machine made the rule fail. It is a fact you can repeat, not an opinion."] },
      { q: "Does a broken rule mean money can be stolen?", a: ["Not by itself. We wrote these rules ourselves, and a broken one shows that the contract does not guarantee what the rule says. In the broken examples we publish, the contract held 0 ETH on Ethereum when we checked on 25 December 2026."] },
      { q: "What does “not settled” mean?", a: ["Nobody has found a proof or a break yet, including us. It tells you nothing about whether the rule holds."] },
      { q: "Why should I believe your results?", a: ["You should not have to. A break <a href='/verify'>runs in your browser</a> on this site. For a proof, download the certificate and check it with two independent solvers using the <a href='/docs'>command-line tool</a>."] },
    ],
  },
  {
    name: "How it compares",
    items: [
      { q: "Is this a replacement for an audit?", a: ["No. An auditor finds problems you did not think to ask about. Apodikt settles the questions you did ask, with evidence. They work well together."] },
      { q: "Why not just ask an AI?", a: ["You can, and miners may use one to look for answers. But an AI’s opinion is not evidence. Here an answer only counts after independent checkers accept it, so it does not matter who or what produced it."] },
      { q: "Free tools can already prove things. Why pay miners?", a: ["Free tools settle easy rules, and those rules earn nothing here. A rule only becomes a paid task when the free tools fail on it within a fixed budget."] },
    ],
  },
  {
    name: "Bittensor and mining",
    items: [
      { q: "Why does this need Bittensor?", a: ["Finding a proof can be very hard, while checking one takes seconds to minutes. That suits an open competition: anyone can search in any way they like, and validators only need to check. Bittensor provides the competition, the shared clock and the payments."] },
      { q: "How do miners get paid?", a: ["Each task has one fixed share of the round. It goes to the miner whose valid answer was sealed on chain first. See <a href='/economics'>Rewards</a> for the exact formula."] },
      { q: "Can miners copy each other?", a: ["During the answer window, only a fingerprint of each answer is public. It is tied to the miner’s own key, so copying it is useless. The answers themselves are published after the deadline."] },
      { q: "Do I need a graphics card to mine?", a: ["No. Our reference miner runs on an ordinary processor. Miners who use AI models to suggest ideas may want one."] },
      { q: "When can I start mining?", a: ["Now, on testnet. Our validator is on a public server and can fetch answers from any miner on subnet 790. Joining costs a little test TAO, which is free and has no value, and rewards on testnet have no value either. Two outside miners have joined so far, as open swaps with the builders of <a href='https://github.com/fexx301/quench'>Quench</a> and <a href='https://github.com/AncungAulia/assay'>Assay</a>. <a href='/docs/miners'>For miners</a> has the steps."] },
    ],
  },
  {
    name: "Contracts",
    items: [
      { q: "Which contracts can be checked?", a: ["Solidity contracts that compile with version 0.8.39 and avoid a few features the model cannot describe, such as inline assembly. When a contract is not supported, the tool says so. It never guesses."] },
      { q: "How do I write a rule?", a: ["As a short true-or-false line in Solidity, such as <code>balances[a] &lt;= totalSupply</code>. Write <code>total(balances)</code> for all entries added up. The rule is added to a copy of the contract. The <a href='/docs'>get started guide</a> has a full example."] },
      { q: "Who can see the code I send in?", a: ["Everyone. Miners have to read it to work on it, and each check gets a public page. Do not send code you want to keep private."] },
      { q: "Where do the contracts on this site come from?", a: ["They are published, verified contracts from Ethereum mainnet. We store each one’s address and a fingerprint of its source, so you can confirm that nothing was changed.", "A program reads published contracts and proposes rules from the names inside them, such as “tokens sold never pass the limit”. We keep a rule only if two free tools fail to settle it and the contract holds no ether or main token when we add it."] },
    ],
  },
];
