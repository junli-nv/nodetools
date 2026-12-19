from inventory_fixtures import DEFAULTS
from nodetools_runtime.commands import operations
from nodetools_runtime.core.report import format_inlet_temperature, render


def _result(readings, error=None):
    return {
        "name": "cp-01",
        "role": "compute",
        "address": "10.0.0.1",
        "cap": "fan",
        "readings": readings,
        "error": error,
    }


def test_fan_line_format():
    result = _result(
        [{"id": "Fan_1", "name": "Front Fan 1", "value": 8500, "health": "OK"}]
    )
    lines = render([result])
    assert lines == ["cp-01: Fan_1,Front_Fan_1,8500,OK"]


def test_psu_line_format():
    result = _result(
        [{"id": "PSU_1", "name": "psu", "value": "1318.8", "health": "OK"}]
    )
    result["cap"] = "psu"
    assert render([result]) == ["cp-01: PSU_1,OK,1319"]


def test_grep_not_ok_compatible():
    result = _result(
        [{"id": "Fan_1", "name": "f", "value": 8500, "health": "OK"},
         {"id": "Fan_2", "name": "f", "value": "NA", "health": "Critical"}]
    )
    lines = render([result])
    assert [line for line in lines if ",OK" not in line] == [
        "cp-01: Fan_2,f,NA,Critical"
    ]


def test_error_line_and_summary():
    result = _result([], error="boom")
    assert render([result]) == ["cp-01: ERROR boom"]
    assert render([result], summary=True) == ["cp-01: ERROR boom"]


def test_summary_counts():
    result = _result(
        [{"id": "a", "name": "a", "value": 1, "health": "OK"},
         {"id": "b", "name": "b", "value": "NA", "health": "Critical"}]
    )
    assert render([result], summary=True) == [
        "cp-01: FAN,compute,total=2,OK=1,nonOK=1"
    ]


def test_fan_default_prefers_rpm_and_details_keep_all_channels():
    result = _result([
        {"id": "1", "name": "Fan 1", "value": 1600, "unit": "RPM", "health": "OK"},
        {"id": "2", "name": "Fan 2", "value": 50, "unit": "%", "health": "Warning"},
        {"id": "3", "name": "Fan 3", "value": "NA", "health": "Unknown"},
    ])
    assert render([result], fan_speeds=True) == ["cp-01: 1600"]
    assert render([result], details=True) == [
        "cp-01: 1,Fan 1,1600,RPM,OK",
        "cp-01: 2,Fan 2,50,%,Warning",
        "cp-01: 3,Fan 3,NA,NA,Unknown",
    ]
    assert "cp-01: 2,Fan_2,50%,Warning" in render([result])


def test_temperature_format_preserves_sensor_name():
    result = _result([
        {"id": "1", "name": "GPU Inlet, Left", "value": 0, "health": "OK"},
        {"id": "2", "name": "CPU Temp", "value": 50, "health": "Warning"},
    ])
    result["cap"] = "temp"
    assert render([result]) == ['cp-01: 1,"GPU Inlet, Left",OK,0', "cp-01: 2,CPU Temp,Warning,50"]
    assert render([result], errors_only=True) == ["cp-01: 2,CPU Temp,Warning,50"]


def test_inlet_only_prints_first_available_temperature():
    result = _result([{"value": "NA"}, {"value": 0.0}, {"value": 27}])
    assert format_inlet_temperature(result) == "cp-01: 0"
    assert format_inlet_temperature(_result([], error="offline")) == "cp-01: NA"


def test_percent_only_and_missing_rotor_readings():
    rows = [{"value": 0, "unit": "Percent"}, {"value": 13, "unit": "%"}]
    assert render([_result(rows)], fan_speeds=True) == ["cp-01: NA"]
    percent = dict(_result(rows), fan_display_unit="%")
    assert render([percent], fan_speeds=True) == ["cp-01: 0%,13%"]
    rows.extend([{"value": 0, "unit": "RPM"}, {"value": "NA", "unit": "RPM"}])
    assert render([_result(rows)], fan_speeds=True) == ["cp-01: 0,NA"]


def test_nodefan_never_substitutes_pwm_for_missing_rpm(monkeypatch, tmp_path, capsys):
    from nodetools_runtime import cli
    inventory = tmp_path / "inventory.ini"
    inventory.write_text(DEFAULTS + "[compute]\ncp-01 host=192.0.2.1\n")
    rows = [{"id": "PWM", "name": "Fan PWM", "unit": "%", "value": 42, "health": "OK"}]
    monkeypatch.setattr(operations.Runner, "stream", lambda self, hosts: iter([_result(rows)]))
    argv = ["nodefan", "cp-01", "-i", str(inventory)]
    assert cli.main(argv) == 1
    output = capsys.readouterr()
    assert output.out.strip() == "cp-01: NA"
    assert "missing RPM" in output.err
    rows.extend([{"unit": "RPM", "value": "NA"}] * 2)
    assert cli.main(argv) == 1
    assert capsys.readouterr().out.strip() == "cp-01: NA,NA"
    rows[1] = {"unit": "RPM", "value": 0}
    assert cli.main(argv) == 0
    assert capsys.readouterr().out.strip() == "cp-01: 0,NA"


def test_power_precision_and_unmodified_json():
    from nodetools_runtime import cli

    row = dict(id="PDB_0_HSC_0_Pwr_0", health="OK", value="in=3386.288343W",
               input_watts=3386.288343, unit="W")
    result = dict(_result([row]), cap="psu")
    assert render([result]) == ["cp-01: PDB_0_HSC_0_Pwr_0,OK,in=3386W"]
    assert operations._json_readings(result)[0]["input_watts"] == 3386.288343
    assert row["value"] == "in=3386.288343W"
    row.update(id="HSC-DC-IN", value=634.5, input_watts=634.5,
               input_volts=50.25, input_amps=12.64)
    result["role"] = "nvswitch"
    assert render([result], details=True) == ["cp-01: HSC-DC-IN,50.3,12.6,635"]
    assert render([result]) == ["cp-01: HSC-DC-IN,OK,635"]
    assert operations._json_readings(result)[0]["input_volts"] == 50.25
    row.update(id="5", value="in=0A/out=0.05A", health="Critical")
    result["role"] = "powershelf"
    assert render([result], errors_only=True) == ["cp-01: 5,Critical,in=0.0A/out=0.1A"]


def test_sensor_display_boundaries():
    from nodetools_runtime.core.report import sensor_text

    assert [sensor_text(v, "V") for v in (220.75, 0, None)] == ["220.8", "0.0", "NA"]
    assert [sensor_text(v, "A") for v in (0.049, -0.01, 1.05)] == ["0.0", "0.0", "1.1"]
    assert [sensor_text(v) for v in (-2.5, 0.49, "NA", float("nan"))] == ["-3", "0", "NA", "NA"]
    row = dict(id="1", name="inlet", value=23.51, health="HIGH")
    result = dict(_result([row]), cap="inlet")
    assert format_inlet_temperature(result) == "cp-01: 24"
    assert render([result]) == ["cp-01: 1,HIGH,24"]
    row.update(unit="Percent", value=63.92)
    result.update(cap="fan", role="powershelf", fan_display_unit="%")
    assert render([result], fan_speeds=True) == ["cp-01: 64%"]
    assert render([result], details=True) == ["cp-01: 1,inlet,64,%,HIGH"]
