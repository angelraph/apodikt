# Every public round on Bittensor testnet, subnet 790

These are the complete records of our first 148 rounds, from 58,295 to 58,476, played from 26 to 30 December 2026. Testnet coins have no value. **Every miner and validator here is ours**, so the records show that the protocol works in public. They do not show competition.

| | |
|---|---|
| Rounds played | 148 |
| Rules settled | 68: 61 proven, 7 broken |
| Rounds with an accepted answer | 38. In the others nothing was accepted, and those shares were burned |
| Answers from our two cheats | 249: 216 from the forger, 33 from the copycat |
| Cheating answers accepted | **0** |

## Judge all of it again

With Linux or WSL, after `scripts/setup.sh`:

```bash
.venv/bin/apodikt recompute evidence/testnet-790
```

It checks every proof, replays every break and works out every payment and weight again. Newer rounds are public as soon as they settle, straight from our validator:

```bash
.venv/bin/apodikt recompute http://91.90.80.176:8090
```

## The 7 rules that broke

Each certificate lists the exact transactions. Contract links go to the published source on Etherscan. A break here is about the rule as we wrote it. It does not mean that anyone lost money.

| Rule | Contract | Round | Sealed at block | Certificate | Weights set in |
|---|---|---|---|---|---|
| Only tickets 1 to 100 can be taken. | [CryptoPot](https://etherscan.io/address/0x1006dc7c926d78ff72301f3a7b869966fb94a32f#code) | 58,317 | 8,747,561 | [file](certificates/dd9180ce316ad8fb7655d9b4778664d2fda85e71ca52019ac8c4d919febe69dd.json) | 8747668-0006 |
| Minting never exceeds the maximum supply. | [FlipBattle](https://etherscan.io/address/0xa047aa7baa7e5d6c9ff84d893fa8a2123bf8be52#code) | 58,320 | 8,748,037 | [file](certificates/543df97c3ae66c467e5a7ae16895186535c4775b0b48cb05cf16f8f149daf9c3.json) | 8748117-0006 |
| Rewards flow only when an end date is set. | [UShardStakingRewards](https://etherscan.io/address/0x9b37039c981151742d8e5539cccf99dc69bb85d5#code) | 58,381 | 8,757,152 | [file](certificates/edd3c7a248fc98359c51837939a1281e8fda57aa97f45c5e1a8b1b8c004050b8.json) | 8757275-0006 |
| The mint amount always matches tokens times price. | [Treasury](https://etherscan.io/address/0x3b3Dce4674179934F43B607529e1362e021aBBe4#code) | 58,382 | 8,757,335 | [file](certificates/6f6c2a1be23652a4b8ee0d3afbbeb4e4cc9d02267802b306df66209be9d0e6e3.json) | 8757418-0008 |
| Rewards flow only when a duration is set. | [UShardStakingRewards](https://etherscan.io/address/0x9b37039c981151742d8e5539cccf99dc69bb85d5#code) | 58,386 | 8,757,963 | [file](certificates/88e263f5e60b546bb3db26a0bf56f45d20b49361772ba636a0355f3d8315886c.json) | 8758016-0008 |
| No single entry of totalTokensClaimed is larger than totalDrypToBeClaimed. | [DriptoMigration](https://etherscan.io/address/0x69c167f6c3e291756b277cf34c35d5722236cc26#code) | 58,435 | 8,765,274 | [file](certificates/627c46aa7dff7d31e51b8540231e50963ebf2053b707047d77a643982446b59c.json) | 8765367-0007 |
| totalClaimedRewards never exceeds totalReward. | [EU21_Italy](https://etherscan.io/address/0x2946930c6abe58e47ab51ef1eef42627a46e2da0#code) | 58,452 | 8,767,824 | [file](certificates/ada16114abfddc5229219f452463959fd4d1e99b61993456bb646dadc12010d1.json) | 8767920-0006 |

## The 61 rules that were proven

<details>
<summary>Show all 61</summary>

| Rule | Contract | Round | Sealed at block | Certificate | Weights set in |
|---|---|---|---|---|---|
| This fee never exceeds 100%. | [KINGCZ](https://etherscan.io/address/0x8DF619c6f4A07d9E4AD8f3e5eb46cd08e5C44463#code) | 58,295 | 8,744,297 | [file](certificates/13cccbb4b3f99ae3f55c8420d98c91645b8cf05a0bf957566a9bc12d998eb65d.json) | 8744377-0006 |
| Fees never exceed 100%. | [ASIA](https://etherscan.io/address/0x4233f284E96D92590a80BF2b19Ba6741FbC35533#code) | 58,295 | 8,744,303 | [file](certificates/f591cd7a55496d35f511ebf6768691f8717c5250945a59741dfb9b1e819a4a8f.json) | 8744377-0006 |
| The stored price always equals the highest price seen. | [Treasury](https://etherscan.io/address/0x3b3Dce4674179934F43B607529e1362e021aBBe4#code) | 58,295 | 8,744,300 | [file](certificates/345cc6d8db9d358a3ecbe258da8807b7aa25e93439055d21baa345701b0dcb5f.json) | 8744377-0006 |
| No listing exists beyond the counter. | [ZikopikaMarketPlace](https://etherscan.io/address/0x4258d0e3c3e2860d0d1eb450aec99aa3a042368e#code) | 58,313 | 8,746,977 | [file](certificates/aa88db16b5789f78cf778d143c142f620da3f3618bbf1cf5663d94bb8fa7f44c.json) | 8747068-0006 |
| A listing is stored under its own number. | [ZikopikaMarketPlace](https://etherscan.io/address/0x4258d0e3c3e2860d0d1eb450aec99aa3a042368e#code) | 58,313 | 8,746,980 | [file](certificates/5ece58697d9685a7e7245e4916384a91a2693b8d945ca91ed3afd9ae816d004f.json) | 8747068-0006 |
| The four counters always add up to the total. | [FlipBattle](https://etherscan.io/address/0xa047aa7baa7e5d6c9ff84d893fa8a2123bf8be52#code) | 58,314 | 8,747,111 | [file](certificates/695a44aac8d6379e75605af8881a3384e9972a76e035cd557c7a92f73ae28e87.json) | 8747218-0006 |
| Fees never exceed 100%. | [FKCASH](https://etherscan.io/address/0x8b07C08638e3C854BfA972E2103174D7F51e9041#code) | 58,314 | 8,747,114 | [file](certificates/1b5a0d5d0b2104001722207350e38baeb2689773c9013bceaefa7caeefb3b456.json) | 8747218-0006 |
| This fee never exceeds 100%. | [FKCASH](https://etherscan.io/address/0x8b07C08638e3C854BfA972E2103174D7F51e9041#code) | 58,315 | 8,747,266 | [file](certificates/f7a3bdf33f85bec4a72165304e341563325cfeb77f818f59e3f1b6e4e1e5ec18.json) | 8747369-0007 |
| This fee never exceeds 100%. | [ASIA](https://etherscan.io/address/0x4233f284E96D92590a80BF2b19Ba6741FbC35533#code) | 58,315 | 8,747,271 | [file](certificates/d9fd27b9ecda4cffef540251b601d5e245b4ad51b0ae734a0b29bedb8ca58667.json) | 8747369-0007 |
| Two of the counters never exceed the total. | [FlipBattle](https://etherscan.io/address/0xa047aa7baa7e5d6c9ff84d893fa8a2123bf8be52#code) | 58,316 | 8,747,402 | [file](certificates/0f1000e624ee1d8e9ac29727016b5227840f0f7fe441a0a2cfaa84c38683e2d9.json) | 8747517-0006 |
| This fee never exceeds 100%. | [FKCASH](https://etherscan.io/address/0x8b07C08638e3C854BfA972E2103174D7F51e9041#code) | 58,316 | 8,747,405 | [file](certificates/bb50710e4eb983ac54065c08529906e48b4a8cde1f265d0d2b542bb901774511.json) | 8747517-0006 |
| A stake is always filed under the NFT it holds. | [Staking](https://etherscan.io/address/0x949c9763636716bbaaa0df70e5afa8dd78544424#code) | 58,321 | 8,748,172 | [file](certificates/fceba868991a82ddd7c44289c95254c51b9b241fb5900f950e00d8f5d5ff30fd.json) | 8748282-0008 |
| This fee never exceeds 100%. | [ASIA](https://etherscan.io/address/0x4233f284E96D92590a80BF2b19Ba6741FbC35533#code) | 58,340 | 8,751,032 | [file](certificates/3b70ceabcd5c14e3dbee45ac9ed8219ceac1dbc6b16f3e6523df561229ef0979.json) | 8751122-0008 |
| Offers are never recorded. | [ZikopikaMarketPlace](https://etherscan.io/address/0x4258d0e3c3e2860d0d1eb450aec99aa3a042368e#code) | 58,341 | 8,751,171 | [file](certificates/85052b1ad0b947feed22cb76670b332b85c5e070ed65b57615e3a30c1aea8fa5.json) | 8751271-0007 |
| Fees never exceed 100%. | [KINGCZ](https://etherscan.io/address/0x8DF619c6f4A07d9E4AD8f3e5eb46cd08e5C44463#code) | 58,341 | 8,751,157 | [file](certificates/38bb0b3a9dd7e60e2b3dd2e20c919063d6201269559f2816552efc3044728806.json) | 8751271-0007 |
| A cool period follows a finished contest. | [CryptoPot](https://etherscan.io/address/0x1006dc7c926d78ff72301f3a7b869966fb94a32f#code) | 58,346 | 8,751,905 | [file](certificates/b590f6f16c5d7130a1ff8b25ad5d5d5653c0af67d83e35d9fec91fee0540a7a9.json) | 8752017-0008 |
| This fee never exceeds 100%. | [KINGCZ](https://etherscan.io/address/0x8DF619c6f4A07d9E4AD8f3e5eb46cd08e5C44463#code) | 58,351 | 8,752,654 | [file](certificates/8f3a2d64522c8585927759b5f4ed43c3179d6fd41961810f03657ed5b3065020.json) | 8752767-0006 |
| A recorded lock is at least a month long. | [TokenTimelock](https://etherscan.io/address/0x21aB368efd099702d83974f9d4345C47b97dF635#code) | 58,381 | 8,757,157 | [file](certificates/b89d087f9b06b1ad4e7ef08ca6d9d1f4cf7e7278bdacc71af2cfc0ed38bf44c0.json) | 8757275-0006 |
| A claim time is recorded only for a real reward. | [TokenRewardContract](https://etherscan.io/address/0xFF7D3CF73f7b6B73B28f864ca244a2F8b1C1efc2#code) | 58,381 | 8,757,174 | [file](certificates/c9db8132ed72b2b1c017f6a4f560fa3495f510e207c7de6f63e028fed6e7fb8b.json) | 8757275-0006 |
| Anyone who received a reward has a claim time. | [TokenRewardContract](https://etherscan.io/address/0xFF7D3CF73f7b6B73B28f864ca244a2F8b1C1efc2#code) | 58,381 | 8,757,171 | [file](certificates/3d3e8c0a1cdabb18a3846b654b17f0d611c8539b012ea6bac58e0ceeddee3130.json) | 8757275-0006 |
| No user is ahead of the reward index. | [UShardStakingRewards](https://etherscan.io/address/0x9b37039c981151742d8e5539cccf99dc69bb85d5#code) | 58,381 | 8,757,168 | [file](certificates/8832e2ed1355f8e922361660918a9b4677746d628931048888f080631aaa87cb.json) | 8757275-0006 |
| A cool period always has a winner block. | [CryptoPot](https://etherscan.io/address/0x1006dc7c926d78ff72301f3a7b869966fb94a32f#code) | 58,381 | 8,757,162 | [file](certificates/bb3d6e97fddc0ce7c435b287f265843e0bd17182453958aa7493954c45ca7804.json) | 8757275-0006 |
| Listings only ever use even numbers. | [ZikopikaMarketPlace](https://etherscan.io/address/0x4258d0e3c3e2860d0d1eb450aec99aa3a042368e#code) | 58,382 | 8,757,340 | [file](certificates/312d81ef80aea2ce7cabfd60071edf6cc65275ac8af362b5e88354c73cb9eaeb.json) | 8757418-0008 |
| Supply never grows. | [CodyfightToken](https://etherscan.io/address/0xf1acfb5d95bc090bc55d8ae58a8df4081d73e009#code) | 58,382 | 8,757,332 | [file](certificates/1d5c72251bac9917aa5fcae6c639e07cd12430a9c4525d3df16dbbda78283e1c.json) | 8757418-0008 |
| No user received more than everyone together. | [TokenRewardContract](https://etherscan.io/address/0xFF7D3CF73f7b6B73B28f864ca244a2F8b1C1efc2#code) | 58,383 | 8,757,456 | [file](certificates/14e86a74d3cbbfb43050ddc051f55019bc3032aee2e8d261a255b5fc3941f8a1.json) | 8757568-0006 |
| A stake with no owner has no start time. | [Staking](https://etherscan.io/address/0x949c9763636716bbaaa0df70e5afa8dd78544424#code) | 58,383 | 8,757,497 | [file](certificates/085bb4da5ec62297718faf530ea82413114bd1ee35f4f690e0763c49a5c3e6f7.json) | 8757568-0006 |
| Reward accounting never runs past the end of the period. | [UShardStakingRewards](https://etherscan.io/address/0x9b37039c981151742d8e5539cccf99dc69bb85d5#code) | 58,384 | 8,757,619 | [file](certificates/ac46f721c91866a2ba416ff2dc43f1c7bddecd63e194abccf93ccea524a530c8.json) | 8757725-0006 |
| The lock and year lengths never change. | [Saving](https://etherscan.io/address/0x784c8f1e70fd86919b2630f5b1536812cd1fdbb4#code) | 58,384 | 8,757,665 | [file](certificates/301771222e5b3e3bc70306bd804ef039a8a7fd34ec76dde5bc72b9a7ab244fce.json) | 8757725-0006 |
| There is always an owner. | [Airdrop](https://etherscan.io/address/0xd9ea54f5dd84a73a3ef3a8af5a8ab5aa6b680b93#code) | 58,428 | 8,764,226 | [file](certificates/7160fde7845f4f4cbaa6c0e441682833ed7eddce3eed2c1a313cd0959de9aed3.json) | 8764322-0006 |
| totalMinted never exceeds extensionSupply. | [LimitedSupplyMintingExtension](https://etherscan.io/address/0x871728061BB985636D0449c7a5B5B6a6Fc4e287b#code) | 58,428 | 8,764,208 | [file](certificates/a42c251db70a4b2bb9c36e020005c9e124b33daeecc2970453cad64698b15b35.json) | 8764322-0006 |
| There is always an owner. | [JHETokenSale](https://etherscan.io/address/0x9e968e73c8dcd4741790ea3af376b5378dc68224#code) | 58,428 | 8,764,215 | [file](certificates/457b7bd5b0c6c913670b9f7aaf4123c0da4a43380bdd12469fbb9ff445f1865e.json) | 8764322-0006 |
| There is always an owner. | [transferPool](https://etherscan.io/address/0xcb16e15522c85f7cfc311a767e05eebca88de5d9#code) | 58,428 | 8,764,229 | [file](certificates/611e2753019991ff7dcd6a8289b207cd6f7f7ef7306be2b6702f8c55b15d348e.json) | 8764322-0006 |
| There is always an owner. | [MALL_TOKENSWAP](https://etherscan.io/address/0x9272a5d3f8738889b053e0d955c38c3cf4377726#code) | 58,429 | 8,764,357 | [file](certificates/ef245937a7da5ff663e442ad93bf07e745739662548448b13125da297fa8bf8c.json) | 8764468-0009 |
| buyFee never goes above 100. | [POTTER](https://etherscan.io/address/0xAe2e5BEaA87C1615aB60F577Dba579d928de81ec#code) | 58,429 | 8,764,380 | [file](certificates/09566e0206643f03ab1f279bd523212b691fbf519252605fda8a118b436d28c0.json) | 8764468-0009 |
| There is always an owner. | [AnySwap](https://etherscan.io/address/0x995900a5e755d5BB4bbD7fd0973851DD4E584B68#code) | 58,429 | 8,764,354 | [file](certificates/e1189a12b41c650774f319daa6ac638fb8a0c0b394b3ba68ad7f8f2a09d34864.json) | 8764468-0009 |
| sellFee never goes above 100. | [POTTER](https://etherscan.io/address/0xAe2e5BEaA87C1615aB60F577Dba579d928de81ec#code) | 58,431 | 8,764,683 | [file](certificates/6c6f55ac7ae69af14484498bbf336752abf1e967370b4223fcdccfd0c0bf68ad.json) | 8764768-0006 |
| There is always an owner. | [ERC20Token](https://etherscan.io/address/0xfb349234ad7e6024c301c5ec684dd072bd8ed23d#code) | 58,431 | 8,764,678 | [file](certificates/6e00ee41e5dee9d0ef7242aeff6c1ba8d3b4e25def461b1b9d5778f9e7b5f937.json) | 8764768-0006 |
| feePercent never goes above 1000. | [MVCStaking](https://etherscan.io/address/0xfe5b81688055e1eda92cc9b15f86b71052f9f7c1#code) | 58,432 | 8,764,801 | [file](certificates/c2e06263d7c2f05284d217d769ebecc3ca51a6f97dbe3fe45a1e8c94c7811a81.json) | 8764923-0006 |
| A bet entry without actor has no value. | [TroyCoin](https://etherscan.io/address/0xc356e4c7f8aa8445c0200da05ea909db46077219#code) | 58,433 | 8,764,987 | [file](certificates/9341037ab9038e3b180350a4743747696d1859ff9245148038f7f6516c681c1b.json) | 8765067-0006 |
| No single entry of amountBurnt is larger than totalBurnt. | [SCXGovernance](https://etherscan.io/address/0xd1fc91c440420ad5f7d1147e66bea3a25db68b0d#code) | 58,435 | 8,765,287 | [file](certificates/c1cd4b8f7365ae951d799663bb5f064d36c151a848abd891bed4802ed5497f79.json) | 8765367-0007 |
| A bet entry without actor has no timestamp. | [TroyCoin](https://etherscan.io/address/0xc356e4c7f8aa8445c0200da05ea909db46077219#code) | 58,436 | 8,765,437 | [file](certificates/55baf8cc4cca4cab75793a056c85b31e9be95f159861e32662866d2a2423878e.json) | 8765517-0007 |
| buyFee never goes above 100. | [TWITTER](https://etherscan.io/address/0xe1a2EBFdc8B80ef283133afD0088c4455Ae9ee50#code) | 58,438 | 8,765,729 | [file](certificates/5099bc9d02bc320899ccbc8653ebd78aee0718eabd461ee29b42f25a6e02d73c.json) | 8765817-0007 |
| No single entry of claimedDividends is larger than totalClaimedDividends. | [StonkerDividend](https://etherscan.io/address/0x882249918044aF91FDCA1B7DE0FFbde637E5F546#code) | 58,441 | 8,766,217 | [file](certificates/6a462afb867a1139d52203666d63cfa02f8ce641f3033cc031490c06efd6acab.json) | 8766272-0006 |
| sellFee never goes above 100. | [UFC](https://etherscan.io/address/0x366eB01634f1F58A4DcE21e29D1E50032550C38c#code) | 58,441 | 8,766,185 | [file](certificates/53dd243ef34e4933ffc76676bc6bb13b127621c81ea2a70b534353f966411514.json) | 8766272-0006 |
| buyFee never goes above 100. | [UFC](https://etherscan.io/address/0x366eB01634f1F58A4DcE21e29D1E50032550C38c#code) | 58,446 | 8,766,939 | [file](certificates/87aba79604f8e3a2111f9c50ed315d0571206cd7550296928b05d160a2aa7946.json) | 8767020-0007 |
| Tokens never appear from nowhere, and none go missing. | [BEP20Token](https://etherscan.io/address/0x66A0e7D2f3DE1043416E3D6b7dc2203557c7395d#code) | 58,446 | 8,766,909 | [file](certificates/841226f65bec1367d39d7994e50a0176a2cf487b6bcc1713fee7eecd64989618.json) | 8767020-0007 |
| startDateOfMining never exceeds endDateOfMining. | [Stake](https://etherscan.io/address/0xd0bd2008d5bb9d9f377268979d028b5217d9e8b3#code) | 58,448 | 8,767,245 | [file](certificates/d7b2f473c3f3e4e159f8879b865d7016ce695d6ae9128e94d8e994c1fa72ace1.json) | 8767324-0006 |
| Tokens never appear from nowhere, and none go missing. | [MyToken](https://etherscan.io/address/0x49c53931f1b19f6ab016262865d8f83e97e6ba80#code) | 58,450 | 8,767,559 | [file](certificates/702fdd5c7a2a927ea22fd923e663069a0ea68784df077b54576e9fdd831f13ba.json) | 8767620-0007 |
| Tokens never appear from nowhere, and none go missing. | [GameFederation](https://etherscan.io/address/0x5a41290104b8f65ece9ed9d67a4d82f8080b7310#code) | 58,451 | 8,767,665 | [file](certificates/7d7f201b2440604d7215e6a002dcb2918f07c2160d7f0c8a11e041a93b906b26.json) | 8767775-0006 |
| sellFee never goes above 100. | [TWITTER](https://etherscan.io/address/0xe1a2EBFdc8B80ef283133afD0088c4455Ae9ee50#code) | 58,451 | 8,767,680 | [file](certificates/275efe1bc5089c8e92173c441c4120ebd94ca24c5347da60338adce35dcc17bc.json) | 8767775-0006 |
| taxPercentage never goes above 100. | [RedRabbitLottery](https://etherscan.io/address/0x1bed3b8551ebb2776bf7c63073bb1504d137abdb#code) | 58,451 | 8,767,704 | [file](certificates/21352ea331b7cc0e7a78453cd58eb7279d71241e65d4cef7334179cfdb1f80c5.json) | 8767775-0006 |
| _tax never goes above 100. | [GaguTip](https://etherscan.io/address/0x943bfe625f69165c567e6a2d44baaff74a12a959#code) | 58,452 | 8,767,806 | [file](certificates/4dba66a08cd89e69f1d67eb8e92ee94de20af85c8dec8d46347400de8190440a.json) | 8767920-0006 |
| Tokens never appear from nowhere, and none go missing. | [ScrappyElonToken](https://etherscan.io/address/0x83aabef999ced4d0798240a272846f2e79eafe9a#code) | 58,452 | 8,767,827 | [file](certificates/83b7abd9312cf73e5404baab50afb9fe61a39da51dc2edaa274f762282582f50.json) | 8767920-0006 |
| A statuses entry without player has no fees. | [RedRabbitLottery](https://etherscan.io/address/0x1bed3b8551ebb2776bf7c63073bb1504d137abdb#code) | 58,455 | 8,768,270 | [file](certificates/b8e06314e9a47c51f933f1fec5db364ebef828405f4071dce5a48da7ad98fa21.json) | 8768371-0008 |
| When isLosslessTurnOffProposed is set, losslessTurnOffTimestamp is set too. | [AAGToken](https://etherscan.io/address/0x5ba19d656b65f1684cfea4af428c23b9f3628f97#code) | 58,458 | 8,768,745 | [file](certificates/55f5c1847c44f0d434d80a779830ec68de1e03877743adb3c19a59738e69d7a8.json) | 8768823-0007 |
| There is always an owner. | [CTMinter](https://etherscan.io/address/0xEACBE2E80A8C1C50849baA00eE8D6F4676B23D68#code) | 58,460 | 8,769,032 | [file](certificates/c40691581e1b16ee6792a516e63960ceb7d8edba160ca997b0e36df72bd441ed.json) | 8769140-0007 |
| Tokens never appear from nowhere, and none go missing. | [Token](https://etherscan.io/address/0xd98608e68Cc7e798d75D46d8694D3085Ea3Ca9AA#code) | 58,461 | 8,769,214 | [file](certificates/c652cdfcf337249fdda4d3716feab55984abcedaaba3fb5501c892100700e6c4.json) | 8769271-0008 |
| Tokens never appear from nowhere, and none go missing. | [MetalkToken](https://etherscan.io/address/0x364fcd7325C035CC4F2cdE8b6c8D7Df5e7Db6589#code) | 58,461 | 8,769,151 | [file](certificates/9b8261b1fea863307ad772484a8572f7bea4d588be9a48bed8fa7d2cdd1121d2.json) | 8769271-0008 |
| Tokens never appear from nowhere, and none go missing. | [ElonHeartsToken](https://etherscan.io/address/0x3c78808347b2c1cd942deb3677cd5437120803b5#code) | 58,470 | 8,770,504 | [file](certificates/00ed5f2a7d074afa2775cf9335ddfd16eaa722568333b6a286133ee0077c32f1.json) | 8770619-0008 |
| There is always an owner. | [Treasury](https://etherscan.io/address/0xe3cc49f9B628efb8021Af924DE32838F78A16553#code) | 58,474 | 8,771,110 | [file](certificates/e41093e206a1d3b37c5d005ede67b1b307254ddc057c47264dc3cf4990b8c6ff.json) | 8771218-0006 |
| An NFT has a winner exactly when it has a bid. | [RiperAuction](https://etherscan.io/address/0x316d5ab453c0246c6db0a88b06a9190434a26619#code) | 58,476 | 8,771,455 | [file](certificates/65c7eb79dc26563c60b13e411cebfa8e70f5b53cd2cd639be71ced08ffd779ca.json) | 8771519-0006 |

</details>

## Reading the files

- `rounds/N.json` holds the tasks drawn, every sealed answer with its block, the reason for each decision, the payments and the weights.
- `certificates/HASH.json` is the answer itself. The seal on chain commits to that hash and to the miner's key.
- "Sealed at block" and "Weights set in" point to Bittensor testnet. The second is a block number and a position inside that block.
- Our cheats first answered in round 58,441.
- In round 58,460 a valid proof went unpaid because its check ran out of time twice. The replay names it.
- From round 58,476 a stronger checker is used. Older rounds are replayed with the checker of their time.
- Gaps are rounds we missed. Until round 58,342 the programs ran on a laptop that sometimes slept. Now they run on [a server that stays on](../../deploy/README.md).

| Key | Whose it is |
|---|---|
| `5GW9xPaW6Hs7LXUrxjjp4ehbvruEFdcZzwcjhjW6ZamYdn7L` | Our validator, which also owns the subnet |
| `5E9tYLKFinBbLSVun6cJkJbfQPogb1BVeDfcpzDSUYc5wzuw` | Our honest miner |
| `5GYnS1jKew66ytiyqpcp5367imKpmG9fot2AYKwnj6KsvCG3` | Our copycat |
| `5CtxSc8ukCnZjDH1AB2f9aCje6rF2wPvJsznQVcCFKy3eLt5` | Our forger |
