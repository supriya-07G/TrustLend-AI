// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

// Local simulator. All amounts represent whole test rupees.
contract Lending {
    enum Stage { None, Submitted, Assessed, Approved, Rejected, Accepted, Funded, Active, Closed }
    struct Loan {
        address borrower;
        uint balance;
        Stage stage;
        bytes32 document;
        bytes32 approval;
    }
    mapping(bytes32 => Loan) public loans;
    address public immutable lender = msg.sender;
    event Recorded(bytes32 indexed id, address indexed actor, Stage stage, uint balance, bytes32 proof);

    function applyFor(bytes32 id, uint amount, bytes32 proof) external {
        require(proof != 0, "missing reference");
        require(msg.sender != lender && amount > 0 && loans[id].stage == Stage.None, "invalid application");
        loans[id] = Loan(msg.sender, amount, Stage.Submitted, 0, 0);
        emit Recorded(id,msg.sender,Stage.Submitted,amount,proof);
    }

    function document(bytes32 id, bytes32 proof) external {
        Loan storage l = loans[id];
        require(msg.sender == l.borrower && l.stage == Stage.Submitted && proof != 0,"document locked");
        l.document = proof;
        emit Recorded(id,msg.sender,l.stage,l.balance,proof);
    }

    function advance(bytes32 id, Stage next, bytes32 proof) external {
        Loan storage l = loans[id];
        require(msg.sender == (next == Stage.Accepted ? l.borrower : lender), "wrong role");
        require(proof != 0, "missing reference");
        Stage s = l.stage;
        require(
            (s == Stage.Submitted && l.document != 0 && next == Stage.Assessed) ||
            (s == Stage.Assessed && (next == Stage.Approved || next == Stage.Rejected)) ||
            (s == Stage.Approved && next == Stage.Accepted) ||
            (s == Stage.Accepted && next == Stage.Funded) ||
            (s == Stage.Funded && next == Stage.Active && l.approval != 0),
            "invalid transition"
        );
        if (next == Stage.Approved) l.approval = proof;
        l.stage = next;
        emit Recorded(id,msg.sender,next,l.balance,proof);
    }

    function repay(bytes32 id, uint amount, bytes32 proof) external {
        Loan storage l = loans[id];
        require(msg.sender == l.borrower && l.stage == Stage.Active,"inactive");
        require(amount > 0 && amount <= l.balance,"invalid payment");
        require(proof != 0, "missing reference");
        l.balance -= amount;
        if (l.balance == 0) l.stage = Stage.Closed;
        emit Recorded(id,msg.sender,l.stage,l.balance,proof);
    }
}
