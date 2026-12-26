import io

from nodetools_runtime import cli


def test_bak_fields_file_and_stdin(tmp_path, monkeypatch, capsys):
    data = (
        "node01: Mode=On\nnode02:Version=1\nnode03:Mode=Off\n"
        "node01:Version=1\nnode04:Version=1\nnode02:Mode=On\n"
        "node03:Version=1\nnode05:ERROR unavailable\n"
    )
    export = tmp_path / "bios.txt"
    export.write_text(data, encoding="utf-8")

    assert cli.main(["bak", "--key-value", str(export)]) == 0
    file_result = capsys.readouterr()
    monkeypatch.setattr("sys.stdin", io.StringIO(data))
    assert cli.main(["bak", "--key-value"]) == 0
    assert capsys.readouterr() == file_result
    assert file_result.out.splitlines() == [
        "Mode",
        "  'On' (2): node[01-02]",
        "  'Off' (1): node03",
        "  <missing> (1): node04",
        "4 nodes compared, 1/2 attributes differ",
    ]
    assert "no settings for node05" in file_result.err


def test_bak_fields_rejects_conflicting_repeated_values(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("node01:Mode=On\nnode01:Mode=Off\n"))

    assert cli.main(["bak", "--key-value"]) == 1
    assert "conflicting values for node01:Mode" in capsys.readouterr().err


def test_bak_groups_arbitrary_host_output(monkeypatch, capsys):
    data = "node01: network ready\nnode03: network down\nnode02: network ready\n"
    for flags in ([], ["-c"], ["-C"]):
        monkeypatch.setattr("sys.stdin", io.StringIO(data))
        assert cli.main(["bak", *flags]) == 0
        output = capsys.readouterr().out
        assert "node[01-02]" in output
        assert "Field differences:" not in output
        if flags != ["-c"]:
            assert "-network ready\n+network down" in output
            assert "3 nodes compared, 2 distinct outputs" in output


def test_bak_combines_text_diff_with_field_summary(monkeypatch, capsys):
    data = (
        "node01:CPLD    0x00 0x0b\nnode01:Bundle    null\n"
        "node02:CPLD    0x00 0x0b\nnode02:Bundle    null\n"
        "node03:Bundle    1.2.3\n"
    )
    monkeypatch.setattr("sys.stdin", io.StringIO(data))

    assert cli.main(["bak", "-C", "--key-value"]) == 0
    output = capsys.readouterr().out
    monkeypatch.setattr("sys.stdin", io.StringIO(data))
    assert cli.main(["bak"]) == 0
    assert capsys.readouterr().out == output
    assert "Reference (2): node[01-02]" in output
    assert "Variant (1): node03" in output
    assert "-Bundle    null\n+Bundle    1.2.3" in output
    header, bundle, cpld = output.split("Field differences:\n", 1)[1].splitlines()[:3]
    assert header.split() == ["Field", "Reported", "values", "(nodes)", "Missing"]
    assert bundle.split() == ["Bundle", "'null'", "(2);", "'1.2.3'", "(1)", "0"]
    assert cpld.split() == ["CPLD", "'0x00", "0x0b'", "(2)", "1"]
    assert len(header) == len(bundle) == len(cpld)


def test_similar_templates(tmp_path, monkeypatch, capsys):
    data = ("n01: Mode=On\nn02: Mode=Off\nn01: GPU=1.2 50%\nn02: GPU=1.3 55%\n"
            "n01: GPU=1.2\nn02: GPU=1.2\nn03: Mode=On\n")
    path = tmp_path / "batch.txt"
    path.write_text(data, encoding="utf-8")
    assert cli.main(["bak", "-C", str(path)]) == 0
    output = capsys.readouterr().out
    assert "n[01-02]" in output
    assert "Mode=O[DIFF1]\nGPU=1.[DIFF2] 5[DIFF3]%\nGPU=1.2\n" in output
    assert "n03\n---------------\nMode=On\n" in output
    assert "Variant" in output
    for args in ([], ["-c"], ["--collect-similar"]):
        monkeypatch.setattr("sys.stdin", io.StringIO(data))
        assert cli.main(["bak", *args]) == 0
        actual = capsys.readouterr().out
        if args == ["--collect-similar"]:
            assert actual == output
        else:
            assert "[DIFF" not in actual


def test_similar_insertions_and_clusters(monkeypatch, capsys):
    data = ("a1: abcdef\na2: abXcdef\na3: abcdef!\na4: abcdef\n"
            "b1: 123456\nb2: 12345\n")
    monkeypatch.setattr("sys.stdin", io.StringIO(data))
    assert cli.main(["bak", "-C"]) == 0
    output = capsys.readouterr().out
    assert "ab[DIFF1]cdef[DIFF2]" in output
    assert "12345[DIFF1]" in output
    assert "a[1-4]" in output


def test_log_analysis_shell_examples():
    import re
    import subprocess
    from pathlib import Path

    docs = Path(__file__).resolve().parents[1] / "docs"

    def examples(language):
        guide = docs / f"LOG-ANALYSIS{language}.md"
        return re.findall(r"^```bash\n(.*?)^```", guide.read_text(encoding="utf-8"), re.M | re.S)

    blocks = examples("")
    assert blocks and blocks == examples(".en")
    for block in blocks:
        subprocess.run(["bash", "-n"], input=block, text=True, check=True)


def test_similar_sectioned_fields_and_missing_nodes(monkeypatch, capsys):
    data = ("n01: [Key BIOS.Setup.1-1#ProcSettings]\n"
            "n01: Mode=RoundRobin\nn01: #Speed=2.40 GHz\n"
            "n02: [Key=BIOS.Setup.1-1#ProcSettings]\nn02: Mode=Linear\n"
            "n03: #Speed=2.40 GHz\nn03: Mode=RoundRobin\n")
    monkeypatch.setattr("sys.stdin", io.StringIO(data))
    assert cli.main(["bak", "-C"]) == 0
    out = capsys.readouterr().out
    assert "n02 (1 node)" in out
    assert "Mode RoundRobin (2) Linear" in " ".join(out.split())
    assert out.index("Mode") < out.index("Missing fields") < out.index("Speed")
    assert "[Key" not in out and "[DIFF" not in out
    monkeypatch.setattr("sys.stdin", io.StringIO(data))
    assert cli.main(["bak", "--key-value"]) == 0
    out = capsys.readouterr().out
    assert "'Linear' (1): n02" in out
    assert "<missing> (1): n02" in out
    assert "[Key" not in out


def test_similar_fields_suppress_constants_and_preserve_errors(monkeypatch, capsys):
    data = "n1: Mode=On\nn2: Mode=On\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(data))
    assert cli.main(["bak", "-C"]) == 0
    assert capsys.readouterr().out.strip() == "2 nodes compared, 0 fields with different values, 0 fields with missing reports"
    monkeypatch.setattr("sys.stdin", io.StringIO(data + "n3: ERROR failed\n"))
    assert cli.main(["bak", "-C"]) == 0
    assert "ERROR failed" in capsys.readouterr().out


def test_grouped_fields_ties_and_multiple_values(monkeypatch, capsys):
    data = ["n1: A=x", "n2: A=y", "n3: A=z", "n1: B=1", "n2: B=1", "n3: B=2",
            "n1: C=on", "n2: C=on", "n3: C=off", "n2: D=", "n1: D=ok"]
    results = []
    for lines in (data, reversed(data)):
        monkeypatch.setattr("sys.stdin", io.StringIO("\n".join(lines)))
        assert cli.main(["bak", "-C"]) == 0
        results.append(capsys.readouterr().out)
    assert results[0] == results[1]
    out = " ".join(results[0].split())
    for v in "xyz":
        assert f"A (none) {v}" in out
    assert "B 1 (2) 2 C on (2) off" in out
    assert "D (none) ''" in out
    assert "++ Missing fields by node group NODELIST: n3 (1 node) # Attribute D" in out


def test_bios_marker_is_scoped_to_identified_hosts(monkeypatch, capsys):
    data = ("n1: #DMA=Disabled\nn1: #Mode=On\nn1: [Key BIOS.Setup.1-1#ProcSettings]\n"
            "n2: DMA=Disabled\nn2: Mode=Off\nn2: [Key=BIOS.Setup.1-1#ProcSettings]\n")
    monkeypatch.setattr("sys.stdin", io.StringIO(data))
    assert cli.main(["bak", "-C"]) == 0
    out = capsys.readouterr().out
    assert "DMA" not in out and "Missing fields" not in out
    assert "Mode" in out and "On" in out and "Off" in out and "#Mode" not in out
    monkeypatch.setattr("sys.stdin", io.StringIO("n1: #DMA=Disabled\nn2: DMA=Disabled\n"))
    assert cli.main(["bak", "-C"]) == 0
    assert "#DMA" in capsys.readouterr().out


def test_grouped_output_layout(monkeypatch, capsys):
    data = "n1: Mode=Off\nn2: Mode=On\nn3: Mode=On\nn1: X=1\nn1: Y=2\nn2: Z=3\nn3: Z=3\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(data))
    assert cli.main(["bak", "-C"]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [
        "", "NODELIST: n1 (1 node)", "# Attribute  Majority (nodes)  This group",
        "  Mode       On (2)            Off", "",
        "++ Missing fields by node group", "NODELIST: n1 (1 node)", "# Attribute", "  Z",
        "", "NODELIST: n[2-3] (2 nodes)", "# Attribute", "  X", "  Y",
    ]
