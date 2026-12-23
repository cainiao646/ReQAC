// SPDX-License-Identifier: MIT
pragma solidity 0.8.38;

/// @notice New local Ethereum reference; NOT a recovered original-author contract.
/// The trusted VN verifies native qualification, holder Ed signature and full SW
/// response Sigma/FS proof OFF CHAIN. This contract does not verify those proofs.
/// No UID, registered identity PK, attributes, DEK, alpha, sigma/mu or private key
/// may be submitted, including in calldata/events. All GrantData fields are public.
contract AtomicGrantRegistry {
    bytes32 public constant PROFILE = sha256("ETH-VN-SWZK-ATOMIC-GRANT-v1");
    bytes32 public constant DOMAIN_TAG = keccak256("ETH-VN-SWZK/deployment-domain/v1");
    bytes32 public constant GRANT_ID_TAG = keccak256("ETH-VN-SWZK/grant-id/v1");
    bytes32 public constant GRANT_DIGEST_TAG = keccak256("ETH-VN-SWZK/grant-digest/v1");
    uint64 public constant MAX_LIFETIME = 60;

    address public immutable registrar;
    address public immutable approvedVN;
    bytes32 public immutable serviceId;
    bytes32 public immutable audience;
    bytes32 public immutable deploymentInstance;
    bytes32 public immutable deploymentDomain;
    mapping(bytes32 => bool) public allowedMethod;

    struct Config {
        address registrar;
        address approvedVN;
        bytes32 serviceId;
        bytes32 audience;
        bytes32 deploymentInstance;
        bytes32 initialStateTag;
    }
    struct ObjectState {
        bool exists;
        uint64 currentVersion;
        bytes32 installRef;
        bytes32 descriptorRef;
        bytes32 cipherDigest;
        bytes32 paramsId;
    }
    // Field order and exact ABI scalar types are frozen in PUBLIC_API_ZH.md.
    struct GrantData {
        bytes32 profile;
        bytes32 deploymentDomain;
        bytes32 objectId;
        uint64 version;
        bytes32 installRef;
        bytes32 descriptorRef;
        bytes32 cipherDigest;
        bytes32 paramsId;
        bytes32 stateTag;
        uint64 stateEpoch;
        bytes32 holderKey;
        bytes32 recipientKey;
        bytes32 serviceId;
        bytes32 audience;
        bytes32 methodBinding;
        bytes32 sourceRef;
        uint64 sourceVersion;
        bytes32 qualificationProofDigest;
        bytes32 requestDigest;
        bytes32 nonce;
        bytes32 requestId;
        bytes32 challengeDigest;
        bytes32 auditProofDigest;
        uint64 issuedAt;
        uint64 expiresAt;
        bytes32 factDigest;
    }
    struct GrantRecord {
        bool exists;
        bytes32 grantDigest;
        uint64 grantedVersion;
        uint64 grantedStateEpoch;
        GrantData grant;
    }
    mapping(bytes32 => ObjectState) private objects;
    // One namespace, not separate nonce/request namespaces; never cleared.
    mapping(bytes32 => mapping(bytes32 => bool)) private used;
    mapping(bytes32 => bool) public usedChallenge;
    mapping(bytes32 => GrantRecord) private grants;
    bytes32 private stateTag;
    uint64 private stateEpoch;

    error Unauthorized();
    error InvalidConfiguration();
    error ObjectCAS();
    error StateCAS();
    error WrongContext();
    error StaleObject();
    error StaleState();
    error TimeWindow();
    error Replay();

    event ObjectAdvanced(bytes32 indexed objectId, uint64 version, bytes32 installRef,
        bytes32 descriptorRef, bytes32 cipherDigest, bytes32 paramsId);
    event StateAdvanced(bytes32 stateTag, uint64 stateEpoch);
    event GrantCommitted(bytes32 indexed grantId, bytes32 indexed grantDigest, GrantData grant);

    constructor(Config memory config, bytes32[] memory methodBindings) {
        if (config.registrar == address(0) || config.approvedVN == address(0) ||
            config.registrar == config.approvedVN || config.deploymentInstance == bytes32(0) ||
            methodBindings.length == 0 || methodBindings.length > 3) revert InvalidConfiguration();
        registrar = config.registrar;
        approvedVN = config.approvedVN;
        serviceId = config.serviceId;
        audience = config.audience;
        deploymentInstance = config.deploymentInstance;
        // No circular reference to this transaction's future receipt or runtime hash.
        deploymentDomain = keccak256(abi.encode(DOMAIN_TAG, PROFILE, block.chainid,
            address(this), config.deploymentInstance));
        stateTag = config.initialStateTag;
        for (uint256 i = 0; i < methodBindings.length; ++i) {
            if (allowedMethod[methodBindings[i]]) revert InvalidConfiguration();
            allowedMethod[methodBindings[i]] = true;
        }
    }
    modifier onlyRegistrar() { if (msg.sender != registrar) revert Unauthorized(); _; }
    modifier onlyVN() { if (msg.sender != approvedVN) revert Unauthorized(); _; }

    function registerOrAdvanceObject(bytes32 objectId, uint64 expectedOldVersion,
        uint64 newVersion, bytes32 installRef, bytes32 descriptorRef,
        bytes32 cipherDigest, bytes32 paramsId) external onlyRegistrar {
        ObjectState storage old = objects[objectId];
        if ((!old.exists && expectedOldVersion != 0) ||
            (old.exists && old.currentVersion != expectedOldVersion) ||
            newVersion <= expectedOldVersion) revert ObjectCAS();
        objects[objectId] = ObjectState(true, newVersion, installRef, descriptorRef, cipherDigest, paramsId);
        emit ObjectAdvanced(objectId, newVersion, installRef, descriptorRef, cipherDigest, paramsId);
    }

    function advanceState(uint64 expectedEpoch, bytes32 newStateTag) external onlyRegistrar {
        if (stateEpoch != expectedEpoch || stateEpoch == type(uint64).max) revert StateCAS();
        stateTag = newStateTag;
        stateEpoch += 1;
        emit StateAdvanced(stateTag, stateEpoch);
    }

    function hashGrant(GrantData calldata g) public view returns (bytes32 grantId, bytes32 grantDigest) {
        grantId = keccak256(abi.encode(GRANT_ID_TAG, deploymentDomain, g.requestDigest));
        grantDigest = keccak256(abi.encode(GRANT_DIGEST_TAG, g));
    }

    /// @dev The successful execution of this transaction is the release linearization point.
    /// All dynamic guards are inside this transaction, not a prior eth_call.
    function consume(GrantData calldata g) external onlyVN returns (bytes32 grantId) {
        if (g.profile != PROFILE || g.deploymentDomain != deploymentDomain ||
            g.serviceId != serviceId || g.audience != audience || !allowedMethod[g.methodBinding])
            revert WrongContext();
        ObjectState storage current = objects[g.objectId];
        if (!current.exists || g.version != current.currentVersion || g.installRef != current.installRef ||
            g.descriptorRef != current.descriptorRef || g.cipherDigest != current.cipherDigest ||
            g.paramsId != current.paramsId) revert StaleObject();
        if (g.stateTag != stateTag || g.stateEpoch != stateEpoch) revert StaleState();
        if (g.issuedAt > block.timestamp || block.timestamp >= g.expiresAt ||
            g.expiresAt <= g.issuedAt || g.expiresAt - g.issuedAt > MAX_LIFETIME) revert TimeWindow();
        // Check both before writing: nonce == requestId in this transaction is valid.
        if (used[g.holderKey][g.nonce] || used[g.holderKey][g.requestId] || usedChallenge[g.challengeDigest])
            revert Replay();
        bytes32 grantDigest;
        (grantId, grantDigest) = hashGrant(g);
        if (grants[grantId].exists) revert Replay();
        used[g.holderKey][g.nonce] = true;
        used[g.holderKey][g.requestId] = true;
        usedChallenge[g.challengeDigest] = true;
        grants[grantId] = GrantRecord(true, grantDigest, g.version, g.stateEpoch, g);
        emit GrantCommitted(grantId, grantDigest, g);
    }

    function getObject(bytes32 objectId) external view returns (ObjectState memory) { return objects[objectId]; }
    function getState() external view returns (bytes32, uint64) { return (stateTag, stateEpoch); }
    function getGrant(bytes32 grantId) external view returns (GrantRecord memory) { return grants[grantId]; }
    function isUsed(bytes32 holderKey, bytes32 id) external view returns (bool) { return used[holderKey][id]; }
}
