// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

contract HealthcareConsent {
    address public immutable registrar;
    mapping(bytes32 => address) public patientWallet;
    mapping(bytes32 => address) public providerWallet;
    mapping(address => bytes32) public providerIdOf;
    struct Consent { bytes32 scopeHash; uint64 expiry; bool granted; }
    struct Anchor { bytes32 patientId; bytes32 providerId; bytes32 recordType; uint64 timestamp; }
    mapping(bytes32 => mapping(bytes32 => Consent)) private consents;
    mapping(bytes32 => Anchor) private anchors;
    uint256 public anchorCount;
    event PatientRegistered(bytes32 indexed patientId, address indexed wallet);
    event ProviderRegistered(bytes32 indexed providerId, address indexed wallet);
    event ConsentGranted(bytes32 indexed patientId, bytes32 indexed providerId, bytes32 scopeHash, uint64 expiry);
    event ConsentRevoked(bytes32 indexed patientId, bytes32 indexed providerId);
    event RecordAnchored(bytes32 indexed patientId, bytes32 indexed recordHash, bytes32 indexed providerId, bytes32 recordType);

    constructor() { registrar = msg.sender; }
    function registerPatient(bytes32 id, address wallet) external {
        require(msg.sender == registrar && id != 0 && wallet != address(0) && patientWallet[id] == address(0), "invalid registration");
        patientWallet[id] = wallet;
        emit PatientRegistered(id, wallet);
    }
    function registerProvider(bytes32 id, address wallet) external {
        require(msg.sender == registrar && id != 0 && wallet != address(0) && providerWallet[id] == address(0) && providerIdOf[wallet] == 0, "invalid registration");
        providerWallet[id] = wallet;
        providerIdOf[wallet] = id;
        emit ProviderRegistered(id, wallet);
    }
    function grantConsent(bytes32 patientId, bytes32 providerId, bytes32 scopeHash, uint64 expiry) external {
        require(msg.sender == patientWallet[patientId], "patient signature required");
        require(providerWallet[providerId] != address(0) && scopeHash != 0 && expiry > block.timestamp, "invalid consent");
        consents[patientId][providerId] = Consent(scopeHash, expiry, true);
        emit ConsentGranted(patientId, providerId, scopeHash, expiry);
    }
    function revokeConsent(bytes32 patientId, bytes32 providerId) external {
        require(msg.sender == patientWallet[patientId] && consents[patientId][providerId].granted, "invalid revocation");
        consents[patientId][providerId].granted = false;
        emit ConsentRevoked(patientId, providerId);
    }
    function hasValidConsent(bytes32 patientId, bytes32 providerId, bytes32 scopeHash) public view returns(bool) {
        Consent memory c = consents[patientId][providerId];
        return c.granted && c.expiry > block.timestamp && c.scopeHash == scopeHash;
    }
    function anchorMedicalRecord(bytes32 patientId, bytes32 recordHash, bytes32 recordType) external {
        bytes32 providerId = providerIdOf[msg.sender];
        require(providerId != 0 && hasValidConsent(patientId, providerId, recordType), "provider consent required");
        require(recordHash != 0 && anchors[recordHash].timestamp == 0, "invalid or duplicate hash");
        anchors[recordHash] = Anchor(patientId, providerId, recordType, uint64(block.timestamp));
        anchorCount++;
        emit RecordAnchored(patientId, recordHash, providerId, recordType);
    }
    function verifyMedicalRecord(bytes32 recordHash) external view returns(bool) { return anchors[recordHash].timestamp != 0; }
    function getConsentStatus(bytes32 patientId, bytes32 providerId) external view returns(Consent memory) { return consents[patientId][providerId]; }
    function getRecordAnchor(bytes32 recordHash) external view returns(Anchor memory) { return anchors[recordHash]; }
}
