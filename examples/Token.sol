// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract Token {
    uint256 public totalSupply;
    uint256 public cap = 1000;
    address owner = msg.sender;
    mapping(address => uint256) public balances;

    function mint(uint256 amount) external {
        require(msg.sender == owner && totalSupply + amount <= cap);
        totalSupply += amount;
        balances[msg.sender] += amount;
    }

    function setCap(uint256 newCap) external {
        require(msg.sender == owner);
        cap = newCap;
    }
}
