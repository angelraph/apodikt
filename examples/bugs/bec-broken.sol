// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

// Rebuilt from public reports about the BeautyChain (BEC) incident, April 2018.
// Solidity did not check for overflow then, so that line is marked unchecked.
contract BecToken {
    mapping(address => uint256) public balances;
    uint256 public totalSupply = 7000000000;

    constructor() {
        balances[msg.sender] = totalSupply;
    }

    function transfer(address to, uint256 value) external {
        balances[msg.sender] -= value;
        balances[to] += value;
    }

    function batchTransfer(address[] calldata receivers, uint256 value) external {
        uint256 count = receivers.length;
        uint256 amount;
        unchecked { amount = count * value; }
        require(count > 0 && count <= 20);
        require(value > 0 && balances[msg.sender] >= amount);
        balances[msg.sender] -= amount;
        for (uint256 i = 0; i < count; i++) {
            balances[receivers[i]] += value;
        }
    }
}
