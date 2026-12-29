// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

// Rebuilt from public reports about the bZx iToken incident, September 2020.
// Only the parts that matter are kept, in today's Solidity.
contract IToken {
    mapping(address => uint256) public balances;
    uint256 public totalSupply;

    function mint() external payable {
        balances[msg.sender] += msg.value;
        totalSupply += msg.value;
    }

    function burn(uint256 amount) external {
        balances[msg.sender] -= amount;
        totalSupply -= amount;
    }

    function transfer(address to, uint256 value) external returns (bool) {
        uint256 balanceFrom = balances[msg.sender];
        uint256 balanceTo = balances[to];
        require(balanceFrom >= value, "balance too low");
        balances[msg.sender] = balanceFrom - value;
        balances[to] = balanceTo + value;
        return true;
    }
}
