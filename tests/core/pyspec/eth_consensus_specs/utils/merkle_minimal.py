from hashlib import sha256

ZERO_BYTES32 = b"\x00" * 32

zerohashes = [ZERO_BYTES32]
for layer in range(1, 100):
    zerohashes.append(sha256(zerohashes[layer - 1] + zerohashes[layer - 1]).digest())


def calc_merkle_tree_from_leaves(values, layer_count=32):
    values = list(values)
    tree = [values[::]]
    for h in range(layer_count):
        if len(values) % 2 == 1:
            values.append(zerohashes[h])
        values = [sha256(values[i] + values[i + 1]).digest() for i in range(0, len(values), 2)]
        tree.append(values[::])
    return tree


def get_merkle_proof(tree, item_index, tree_len=None):
    proof = []
    for i in range(tree_len if tree_len is not None else len(tree)):
        subindex = (item_index // 2**i) ^ 1
        proof.append(tree[i][subindex] if subindex < len(tree[i]) else zerohashes[i])
    return proof
