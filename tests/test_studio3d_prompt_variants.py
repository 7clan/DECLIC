from scripts.studio3d_prompt_variants import transform,EXAMPLES
def test_only_prompt_intervention():
    prompt='common\n- Optional tools (parent-space coordinates): api.cylinder(a,b,r,material)\n- api.label(text,object,offset)\nNarrate only what the lesson actually depicts, in context.\n{"question":"same","excerpts":[1]}'
    assert transform(prompt,"helpers")==prompt
    pure=transform(prompt,"pure")
    assert "api.cylinder(" not in pure and "api.label(" in pure
    assert pure.endswith('{"question":"same","excerpts":[1]}')
    example=transform(prompt,"examples")
    assert EXAMPLES in example and example.replace("\n"+EXAMPLES,"",1)==prompt
