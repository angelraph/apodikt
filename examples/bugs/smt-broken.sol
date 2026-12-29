// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

// Rebuilt from public reports about the SmartMesh (SMT) incident, April 2018.
// The signature check is left out: the attacker signed for an account of their own.
contract SmtToken {
    mapping(address => uint256) public balances;
    uint256 public totalSupply = 3141592653;

    constructor() {
        balances[msg.sender] = totalSupply;
    }

    function transfer(address to, uint256 value) external {
        balances[msg.sender] -= value;
        balances[to] += value;
    }

    function transferProxy(address to, uint256 value, uint256 fee) external {
        unchecked {
            require(balances[tx.origin] >= fee + value);
            balances[to] += value;
            balances[msg.sender] += fee;
            balances[tx.origin] -= value + fee;
        }
    }
}
