#!/usr/bin/env python3
"""Rebuild a streaming DPDFNet graph so one run processes several frames.

    python build_multiframe.py SOURCE.onnx TARGET.onnx      (needs onnx)

The exported graphs process one 10 ms frame per run, and spend most of their
time on the overhead of about a thousand small operations. This writes the same
network with the same weights and a variable number of frames: 1 to 8 per run.
Every stage remains causal and keeps its delay. The recurrent layers become
ONNX GRU operators; convolution history has one unused frame less, so the
state is smaller and not interchangeable with that of the source graph.
"""
import sys
import numpy as np
import onnx
from onnx import helper as H, numpy_helper as N, TensorProto

MAX_FRAMES = 8


class Source:
    """The weights of the exported graph, in order of use."""
    def __init__(self, model):
        self.meta = {p.key: p.value for p in model.metadata_props}
        self.values = {i.name: N.to_array(i) for i in model.graph.initializer}
        for n in model.graph.node:
            if n.op_type == 'Constant':
                self.values[n.output[0]] = N.to_array(n.attribute[0].t)
        self.nodes = [n for n in model.graph.node if n.op_type != 'Constant']
        self.convs = iter(self.weights('Conv'))
        self.intra = iter([n for n in self.nodes if n.op_type == 'GRU'])
        self.intra_fc = iter([n for n in self.nodes if n.op_type == 'MatMul' and any(self.shape(x) == (128, 64) for x in n.input)])
        self.grouped = iter([self.values[x] for n in self.nodes if n.op_type == 'MatMul' for x in n.input if len(self.shape(x) or ()) == 3])

    def shape(self, name):
        return self.values[name].shape if name in self.values else None

    def weights(self, op):
        return [[self.values[x] for x in n.input[1:] if x] for n in self.nodes if n.op_type == op]


class Graph:
    def __init__(self):
        self.nodes, self.init, self.count = [], [], 0

    def const(self, value, kind=None):
        value = np.asarray(value, dtype=kind) if kind else np.asarray(value)
        self.count += 1
        name = f'c{self.count}'
        self.init.append(N.from_array(np.ascontiguousarray(value) if value.ndim else value, name))
        return name

    def op(self, kind, *inputs, outputs=1, **attributes):
        self.count += 1
        names = [f't{self.count}_{i}' for i in range(outputs)]
        inputs = [x if isinstance(x, str) else self.const(x, None if isinstance(x, np.ndarray) else np.float32) for x in inputs]
        self.nodes.append(H.make_node(kind, inputs, names, **attributes))
        return names[0] if outputs == 1 else names

    def ints(self, *v): return self.const(v, np.int64)
    def reshape(self, x, *shape): return self.op('Reshape', x, self.ints(*shape))
    def transpose(self, x, *perm): return self.op('Transpose', x, perm=perm)
    def slice(self, x, axis, start, end): return self.op('Slice', x, self.ints(start), end if isinstance(end, str) else self.ints(end), self.ints(axis))
    def concat(self, *x, axis): return self.op('Concat', *x, axis=axis)


def convert(model):
    src, g = Source(model), Graph()
    V = src.values
    sizes, initial_views, new_states = [], [], []

    def state(*shape):
        name = f'state{len(sizes)}'
        sizes.append(int(np.prod(shape)))
        initial_views.append(name)
        return g.reshape(name, *shape)

    def keep(x): new_states.append(g.reshape(x, -1))

    def scalar(op_type, k):
        """The k-th scalar constant used by op_type, as in the source graph."""
        found = [V[x] for n in src.nodes if n.op_type == op_type for x in n.input if x in V and V[x].size == 1]
        return float(found[k].reshape(()))

    spec_gain, log_scale, keep_rate, new_rate = (scalar('Mul', k) for k in range(4))
    out_gain = scalar('Mul', -1)
    frames = g.op('Slice', g.op('Shape', 'spec'), g.ints(1), g.ints(2), g.ints(0))
    triangle = np.array([[keep_rate ** (t - k) * new_rate if k <= t else 0 for k in range(MAX_FRAMES)] for t in range(MAX_FRAMES)], np.float32)
    decay = np.array([[keep_rate ** (t + 1)] for t in range(MAX_FRAMES)], np.float32)
    zero2 = g.ints(0, 0)
    mix = g.op('Slice', triangle, zero2, g.concat(frames, frames, axis=0), g.ints(0, 1))
    decays = g.op('Slice', decay, g.ints(0), frames, g.ints(0))

    def running_mean(x, bins):
        y = g.op('Add', g.op('MatMul', decays, state(1, 1, bins)), g.op('MatMul', mix, x))
        keep(g.slice(y, 1, -1, 2**62))
        return y

    def history(x, axis, shape):
        """Prepend the frames that the next causal stage still needs."""
        joined = g.concat(state(*shape), x, axis=axis)
        keep(g.slice(joined, axis, -shape[axis], 2**62))
        return joined

    def conv(x, weights, pads=(0, 0), stride=1, group=1):
        w = weights[0]
        return g.op('Conv', x, *weights, group=group, kernel_shape=w.shape[2:], strides=[1, stride], pads=[0, pads[0], 0, pads[1]])

    def separable(x, stride):
        depthwise, pointwise = next(src.convs), next(src.convs)
        return g.op('Relu', conv(conv(x, depthwise, (1, 1), stride, 64), pointwise))

    def gru(x, name, batch, size):
        def zrh(a): r, z, h = np.split(a, 3); return np.concatenate((z, r, h))
        cell = [V[name + k] for k in ('weight_ih', 'weight_hh', 'bias_ih', 'bias_hh')]
        w, r, wb, rb = map(zrh, cell)
        y, last = g.op('GRU', x, w[None], r[None], np.concatenate((wb, rb))[None], '', state(1, batch, size),
                       outputs=2, hidden_size=size, linear_before_reset=1)
        keep(last)
        return g.op('Squeeze', y, g.ints(1))

    def normalize(x, prefix):
        return g.op('LayerNormalization', x, V[prefix + '.weight'], V[prefix + '.bias'], axis=-1, epsilon=EPS)

    EPS = next(a.f for n in src.nodes if n.op_type == 'LayerNormalization' for a in n.attribute if a.name == 'epsilon')

    def dual_path(x, prefix, bins):
        """[1,64,T,F] in; [T,F,64] out."""
        y = g.transpose(g.reshape(x, 64, -1, bins), 1, 2, 0)
        block = 0
        while f'{prefix}.blocks.{block}.fc_intra.bias' in V:
            p = f'{prefix}.blocks.{block}'
            node, fc = next(src.intra), next(src.intra_fc)
            across = g.transpose(y, 1, 0, 2)
            z = g.op('GRU', across, *[V[n] for n in node.input[1:4]], hidden_size=64, linear_before_reset=1, direction='bidirectional')
            z = g.reshape(g.transpose(z, 2, 0, 1, 3), -1, bins, 128)
            z = g.op('Add', g.op('MatMul', z, next(V[n] for n in fc.input if n in V)), V[p + '.fc_intra.bias'])
            y = g.op('Add', y, normalize(z, p + '.ln_intra'))
            z = gru(y, p + '.inter_gru.grucell.', bins, 64)
            z = g.op('Add', g.op('MatMul', z, V[p + '.fc_inter.weight'].T), V[p + '.fc_inter.bias'])
            y = g.op('Add', y, normalize(z, p + '.ln_inter'))
            block += 1
        return y

    def grouped(x, bias):
        w = next(src.grouped)
        z = g.op('MatMul', g.transpose(g.reshape(x, -1, w.shape[0], w.shape[1]), 1, 0, 2), w)
        return g.op('Add', g.reshape(g.transpose(z, 1, 0, 2), -1, w.shape[0] * w.shape[2]), V[bias])

    def sequence(x, prefix, layers):
        x = g.op('Unsqueeze', x, g.ints(1))
        for i in range(layers):
            x = gru(x, f'{prefix}.{i}.grucell.', 1, 256)
        return g.op('Squeeze', x, g.ints(1))

    # Features
    spec = g.op('Mul', 'spec', spec_gain)
    power = g.op('ReduceSum', g.op('Mul', spec, spec), g.ints(-1), keepdims=0)
    level = g.op('MatMul', power, V['model.erb_fb'])
    level = g.op('Mul', g.op('Div', g.op('Log', g.op('Add', level, scalar('Add', 0))), scalar('Div', 0)), log_scale)
    erb = g.op('Div', g.op('Sub', level, running_mean(level, 32)), scalar('Div', 1))
    low = g.slice(spec, 2, 0, 96)
    magnitude = g.op('Sqrt', g.op('ReduceSum', g.op('Mul', low, low), g.ints(-1), keepdims=0))
    unit = g.op('Sqrt', g.op('Add', running_mean(magnitude, 96), scalar('Add', 1)))
    low = g.op('Div', low, g.op('Unsqueeze', unit, g.ints(-1)))

    # Encoder
    e0 = g.op('Relu', conv(history(g.op('Unsqueeze', erb, g.ints(1)), 2, (1, 1, 2, 32)), next(src.convs), (1, 1)))
    e1 = separable(e0, 2)
    e2 = separable(e1, 2)
    e3 = separable(e2, 1)
    erb_path = dual_path(e3, 'model.enc.dprnn_erb', 8)
    halves = [next(src.convs)[0], next(src.convs)[0]]
    c0 = conv(history(g.transpose(low, 0, 3, 1, 2), 2, (1, 2, 2, 96)), [np.concatenate(halves)], (1, 1), group=2)
    c0 = g.op('Relu', conv(c0, next(src.convs)))
    c1 = separable(c0, 2)
    df_path = dual_path(c1, DF_PATH(V), 48)
    df_path = g.op('Relu', grouped(df_path, 'model.enc.df_fc_emb.0.bias'))
    both = g.concat(g.reshape(erb_path, -1, 512), df_path, axis=-1)
    x = g.op('Relu', grouped(both, 'model.enc.emb_gru.linear_in.0.bias'))
    embedding = g.op('Relu', grouped(sequence(x, 'model.enc.emb_gru.gru', 1), 'model.enc.emb_gru.linear_out.0.bias'))

    # Gain decoder
    x = g.op('Relu', grouped(embedding, 'model.erb_dec.emb_gru.linear_in.0.bias'))
    x = g.op('Relu', grouped(sequence(x, 'model.erb_dec.emb_gru.gru', 2), 'model.erb_dec.emb_gru.linear_out.0.bias'))
    x = g.op('Unsqueeze', g.transpose(g.reshape(x, -1, 8, 64), 2, 0, 1), g.ints(0))

    def skip(y, x): return g.op('Add', g.op('Relu', conv(y, next(src.convs), group=64)), x)

    def upsample(x, bins):
        pair = [next(src.convs)[0], next(src.convs)[0]]
        y = conv(x, [np.stack(pair, 1).reshape(128, 1, 1, 3)], (1, 1), group=64)
        y = g.transpose(g.reshape(y, 1, 64, 2, -1, bins), 0, 1, 3, 4, 2)
        return g.op('Relu', conv(g.reshape(y, 1, 64, -1, 2 * bins), next(src.convs)))
    x = separable(skip(e3, x), 1)
    x = upsample(skip(e2, x), 8)
    x = upsample(skip(e1, x), 16)
    gains = g.op('Sigmoid', conv(skip(e0, x), next(src.convs), (1, 1)))
    gains = g.op('MatMul', g.reshape(gains, 1, -1, 32), V['model.erb_inv_fb'])

    # Deep-filter decoder
    x = g.op('Relu', grouped(embedding, 'model.df_dec.df_gru.linear_in.0.bias'))
    x = sequence(x, 'model.df_dec.df_gru.gru', 2)
    x = g.op('Add', x, grouped(embedding, 'model.df_dec.df_skip.bias'))
    halves = [next(src.convs)[0], next(src.convs)[0]]
    p = conv(history(c0, 2, (1, 64, 4, 96)), [np.concatenate(halves)], group=2)
    p = g.transpose(g.op('Relu', conv(p, next(src.convs))), 0, 2, 3, 1)
    x = g.reshape(g.op('Tanh', grouped(x, 'model.df_dec.df_out.0.bias')), 1, -1, 96, 10)
    taps = g.reshape(g.op('Add', x, p), 1, -1, 96, 5, 2)

    # Two frames of lookahead, then gains and the five-frame complex filter.
    now = frames
    delayed = g.slice(history(spec, 1, (1, 2, 161, 2)), 1, 0, now)
    taps = g.slice(history(taps, 1, (1, 2, 96, 5, 2)), 1, 0, now)
    masked = history(g.op('Mul', delayed, g.op('Unsqueeze', gains, g.ints(-1))), 1, (1, 4, 161, 2))
    order = np.add.outer(np.arange(MAX_FRAMES), np.arange(5)).astype(np.int64)
    window = g.op('Gather', g.slice(masked, 2, 0, 96), g.slice(g.const(order), 0, 0, now), axis=1)
    window = g.transpose(window, 0, 1, 3, 2, 4)  # frame, bin, tap, re/im
    ar, ai = g.op('Split', window, axis=-1, outputs=2)
    br, bi = g.op('Split', taps, axis=-1, outputs=2)

    def total(a, b, c, d, kind):
        return g.op('ReduceSum', g.op(kind, g.op('Mul', a, b), g.op('Mul', c, d)), g.ints(3), keepdims=0)
    filtered = g.concat(total(ar, br, ai, bi, 'Sub'), total(ar, bi, ai, br, 'Add'), axis=-1)
    middle = g.slice(g.slice(masked, 1, 2, -2), 2, 96, 2**62)
    out = g.op('Mul', g.concat(filtered, middle, axis=2), out_gain)
    g.nodes.append(H.make_node('Identity', [out], ['spec_e']))
    g.nodes.append(H.make_node('Concat', new_states, ['state_out'], axis=0))
    g.nodes.insert(0, H.make_node('Split', ['state_in', g.ints(*sizes)], initial_views, axis=0))
    left = sum(1 for _ in src.convs) + sum(1 for _ in src.intra) + sum(1 for _ in src.grouped)
    if left:
        raise ValueError(f'{left} source layers were not used')
    total_size = sum(sizes)
    f = TensorProto.FLOAT
    graph = H.make_graph(g.nodes, 'dpdfnet_multiframe',
                         [H.make_tensor_value_info('spec', f, [1, 'frames', 161, 2]), H.make_tensor_value_info('state_in', f, [total_size])],
                         [H.make_tensor_value_info('spec_e', f, [1, 'frames', 161, 2]), H.make_tensor_value_info('state_out', f, [total_size])], g.init)
    result = H.make_model(graph, opset_imports=[H.make_opsetid('', 17)], ir_version=8, producer_name='SSB Speech Lab build_multiframe.py')
    H.set_model_props(result, {**src.meta, 'state_size': str(total_size), 'max_frames': str(MAX_FRAMES)})
    onnx.checker.check_model(result, full_check=True)
    return result


def DF_PATH(values):
    return next(k.split('.blocks.')[0] for k in values if k.endswith('fc_intra.bias') and 'dprnn_erb' not in k)


if __name__ == '__main__':
    onnx.save(convert(onnx.load(sys.argv[1])), sys.argv[2])
