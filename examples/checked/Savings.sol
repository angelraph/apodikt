// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

/// A small savings box. Our GitHub check asks the subnet about both rules below on every change.
contract Savings {
    /// @custom:apodikt total(deposits) == totalDeposits
    mapping(address => uint256) public deposits;

    /// @custom:apodikt totalDeposits <= LIMIT
    uint256 public totalDeposits;

    uint256 public constant LIMIT = 100 ether;

    function deposit() external payable {
        require(totalDeposits + msg.value <= LIMIT, "the box is full");
        deposits[msg.sender] += msg.value;
        totalDeposits += msg.value;
    }

    function withdraw(uint256 amount) external {
        deposits[msg.sender] -= amount;
        totalDeposits -= amount;
        (bool sent, ) = msg.sender.call{value: amount}("");
        require(sent, "payment failed");
    }
}
