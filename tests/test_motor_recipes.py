"""Conversion/composition invariants plus opt-in real repository route checks."""
from __future__ import annotations

from copy import deepcopy
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

SKILL = Path(__file__).resolve().parents[1] / 'plugins/mindie-agent/skills/motor-config-edit'


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(SKILL / 'scripts'))
    return tuple(importlib.import_module(x) for x in ('recipes', 'recipe_features', 'recipe_sources'))


def pd_config():
    result = {'motor_deploy_config': {'hardware_type': '800I_A2'}}
    for role, port in [('prefill', '30001'), ('decode', '30002')]:
        result[f'motor_engine_{role}_config'] = {'engine_type': 'vllm', 'engine_config': {
            'max_model_len': 8192, 'kv_transfer_config': {
                'kv_connector': 'MooncakeHybridConnector',
                'kv_role': 'kv_producer' if role == 'prefill' else 'kv_consumer',
                'kv_port': port, 'engine_id': role, 'kv_connector_extra_config': {'custom': True}}}}
    return result


@pytest.fixture
def feature_source(tmp_path):
    source = tmp_path / 'source'
    for spec in (SKILL / 'references/features').glob('*.json'):
        for relative in json.loads(spec.read_text())['evidence']:
            path = source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('ock.mmc.local_service.protocol = device_rdma\nock.mmc.local_service.dram.size = 0GB\n')
    return source


def test_mmc_preserves_transfer_and_is_idempotent(modules, feature_source):
    _, features, _ = modules
    config = pd_config()
    original = deepcopy(config)
    def apply(enable, disable):
        return features.apply_features(config, feature_source, SKILL / 'references/features', enable, disable, {})
    apply(['mmc'], [])
    once = deepcopy(config)
    apply(['MMC池化'], [])
    assert config == once
    for role in ('prefill', 'decode'):
        key = f'motor_engine_{role}_config'
        transfer = config[key]['engine_config']['kv_transfer_config']
        assert transfer['kv_connector_extra_config']['connectors'][0] == original[key]['engine_config']['kv_transfer_config']
        assert len(transfer['kv_connector_extra_config']['connectors']) == 2
    apply([], ['mmc'])
    assert config == original


def test_mmc_conflict_and_hardware_mode_block(modules, feature_source):
    _, features, _ = modules
    for store, options in [({'backend': 'mooncake'}, {}), ({}, {'mmc': {'local_service_mode': 'standalone'}})]:
        config = pd_config()
        config['kv_cache_store_config'] = store
        with pytest.raises(ValueError):
            features.apply_features(config, feature_source, SKILL / 'references/features', ['mmc'], [], options)


def test_prefix_feature_resolves_negative_alias(modules, feature_source):
    _, features, _ = modules
    config = pd_config()
    for section in config.values():
        if 'engine_config' in section:
            section['engine_config']['no_enable_prefix_caching'] = True
    features.apply_features(config, feature_source, SKILL / 'references/features', ['prefix-cache'], [], {})
    for section in config.values():
        if 'engine_config' in section:
            assert section['engine_config']['enable-prefix-caching'] is True
            assert 'no_enable_prefix_caching' not in section['engine_config']


def test_literal_reader_never_executes_shell(modules, tmp_path):
    _, _, sources = modules
    marker = tmp_path / 'must-not-exist'
    for body in [f'vllm serve x --tensor-parallel-size $(touch {marker})',
                 'export X=$(hostname)\nvllm serve x --tensor-parallel-size 1',
                 'vllm serve x --tensor-parallel-size 1 && echo bad',
                 'source custom-env.sh\nvllm serve x --tensor-parallel-size 1']:
        with pytest.raises(ValueError):
            sources.literal_command(body)
    assert not marker.exists()


def test_unknown_flag_does_not_get_dropped(modules, tmp_path):
    recipes, _, _ = modules
    with pytest.raises(ValueError, match='unsupported vLLM flag'):
        recipes.convert({'args': ['x', '--not-supported', '1'], 'exports': {}}, tmp_path)


def test_unavailable_repository_is_not_no_match(modules, tmp_path):
    _, _, sources = modules
    with pytest.raises(ValueError, match='unavailable'):
        sources.discover(tmp_path, tmp_path, 'missing', '800I_A2', None)


def test_exact_model_identity(modules):
    _, _, sources = modules
    assert sources.identity_matches('DeepSeek-V4.1-Flash', 'deepseek_v4.1_flash')
    assert not sources.identity_matches('DeepSeek-V4-Flash', 'DeepSeek-V4.1-Flash')
    assert not sources.identity_matches('Qwen3-32B-W8A8', 'Qwen3-32B-W4A4')


REAL_MOTOR = os.environ.get('MOTOR_RECIPE_SOURCE')
REAL_ASCEND = os.environ.get('ASCEND_RECIPE_SOURCE')


@pytest.mark.skipif(not (REAL_MOTOR and REAL_ASCEND), reason='explicit real repository sources not supplied')
@pytest.mark.parametrize('model,hw,feature,expected', [
    ('GLM-5.3-Flash', 'A2', ['mmc'], 'motor'),
    ('DeepSeek-V4-Flash', 'A3', ['mmc'], 'motor'),
    ('Qwen3-32B-W8A8', 'A2', [], 'vllm-ascend'),
    ('Qwen3-32B-W4A4', 'A3', [], 'vllm-ascend'),
    ('Motor-No-Such-Model-991', 'A2', [], None),
])
def test_real_repository_routes(tmp_path, model, hw, feature, expected):
    output = tmp_path / 'recipe'
    cmd = [sys.executable, str(SKILL / 'scripts/recipes.py'), 'prepare',
           '--motor-root', REAL_MOTOR, '--ascend-root', REAL_ASCEND,
           '--model', model, '--hardware', hw, '--output', str(output),
           '--image', 'existing-image:validation-only', '--job-id', 'motor-recipe-check',
           '--model-path', '/weights/selected', '--weight-mount-path', '/weights',
           '--served-model-name', 'selected']
    for name in feature:
        cmd += ['--feature', name]
    if feature:
        cmd += ['--feature-options', json.dumps({'mmc': {'dram_size': '1GB',
                 'protocol': 'device_rdma' if hw == 'A2' else 'device_sdma'}})]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    report = json.loads(result.stdout)
    if expected is None:
        assert result.returncode == 2, report
        assert report['status'] == 'not_found'
        assert not output.exists()
        return
    assert result.returncode == 0, report
    assert report['source'] == expected
    assert report['status'] == 'candidate_generated'
    assert report['runtime_verified'] is False
    assert len(report['candidate']['provenance']['sha256']) == 64
    config = json.loads((output / 'user_config.json').read_text())
    env = json.loads((output / 'env.json').read_text())
    if feature:
        for role in ('prefill', 'decode'):
            connectors = config[f'motor_engine_{role}_config']['engine_config']['kv_transfer_config']['kv_connector_extra_config']['connectors']
            assert len(connectors) == 2
            assert connectors[1]['kv_connector_extra_config']['backend'] == 'memcache'
            if model.startswith('DeepSeek'):
                assert connectors[0]['kv_connector'] == 'MooncakeHybridConnector'
        assert len(report['setup_files']) == 2
        active = output / 'mmc/mmc-local-inprocess.conf'
        assert 'ock.mmc.local_service.dram.size = 1GB' in active.read_text()
    else:
        engine = config['motor_engine_union_config']['engine_config']
        assert engine['tensor_parallel_size'] == (4 if 'W8A8' in model else 2)
        assert engine['quantization'] == 'ascend'
        assert isinstance(engine['compilation_config'], dict)
        assert 'ASCEND_RT_VISIBLE_DEVICES' not in env['motor_engine_union_env']
    # Preparing the same output again must fail without replacing any file.
    before = (output / 'user_config.json').read_bytes()
    again = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    assert again.returncode == 3
    assert (output / 'user_config.json').read_bytes() == before


def test_contradictory_flags_block_conversion(modules, tmp_path):
    recipes, _, _ = modules
    with pytest.raises(ValueError, match='contradictory'):
        recipes.convert({'args': ['x', '--enable-prefix-caching', '--no-enable-prefix-caching'], 'exports': {}}, tmp_path)


def test_mmc_requires_pd_and_positive_capacity(modules, feature_source):
    _, features, _ = modules
    union = {'motor_deploy_config': {'hardware_type': '800I_A2'},
             'motor_engine_union_config': {'engine_type': 'vllm', 'engine_config': {}}}
    with pytest.raises(ValueError, match='P/D'):
        features.apply_features(union, feature_source, SKILL / 'references/features', ['mmc'], [], {})
    with pytest.raises(ValueError, match='positive'):
        features.apply_features(pd_config(), feature_source, SKILL / 'references/features', ['mmc'], [],
                                {'mmc': {'dram_size': '0GB', 'protocol': 'device_rdma'}})


def test_explicit_base_composes_without_recipe_search(tmp_path, feature_source):
    base = tmp_path / 'user-base'
    base.mkdir()
    original = pd_config()
    original['motor_deploy_config']['job_id'] = 'preserve-user-job'
    (base / 'user_config.json').write_text(json.dumps(original))
    (base / 'env.json').write_text(json.dumps({'motor_common_env': {'KEEP': 'value'}}))
    output = tmp_path / 'composed'
    cmd = [sys.executable, str(SKILL / 'scripts/recipes.py'), 'compose', '--motor-root', str(feature_source),
           '--base-config', str(base), '--feature', 'mmc', '--output', str(output)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    report = json.loads(result.stdout)
    assert result.returncode == 0, report
    assert report['source'] == 'user'
    assert json.loads((base / 'user_config.json').read_text()) == original
    composed = json.loads((output / 'user_config.json').read_text())
    assert composed['motor_deploy_config']['job_id'] == 'preserve-user-job'
    assert json.loads((output / 'env.json').read_text()) == {'motor_common_env': {'KEEP': 'value'}}
    assert any('not resolved' in x for x in report['pending_checks'])


def test_chinese_alias_does_not_match_unrelated_chinese_feature(modules, feature_source):
    _, features, _ = modules
    config = pd_config()
    features.apply_features(config, feature_source, SKILL / 'references/features', ['前缀缓存'], [], {})
    with pytest.raises(ValueError, match='Unknown feature'):
        features.apply_features(config, feature_source, SKILL / 'references/features', ['未知的其他功能'], [], {})
