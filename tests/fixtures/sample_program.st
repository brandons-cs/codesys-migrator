PROGRAM GateControl
VAR_INPUT
    OpenCmd : BOOL;
    CloseCmd : BOOL;
    EmergencyStop : BOOL;
END_VAR
VAR_OUTPUT
    GateOpen : BOOL;
    GateClosed : BOOL;
    Alarm : BOOL;
END_VAR
VAR
    OpenTimer : TON;
    CloseTimer : TON;
    MotorRun : BOOL;
    Position : REAL := 0.0;
    MaxPosition : REAL := 100.0;
    StepSize : REAL := 2.5;
    Readings : ARRAY[0..9] OF REAL;
    ReadIndex : INT := 0;
END_VAR

IF EmergencyStop THEN
    MotorRun := FALSE;
    Alarm := TRUE;
    RETURN;
END_IF

Alarm := FALSE;

IF OpenCmd AND NOT GateOpen THEN
    MotorRun := TRUE;
    Position := Position + StepSize;
    IF Position >= MaxPosition THEN
        Position := MaxPosition;
        GateOpen := TRUE;
        GateClosed := FALSE;
        MotorRun := FALSE;
    END_IF
ELSIF CloseCmd AND NOT GateClosed THEN
    MotorRun := TRUE;
    Position := Position - StepSize;
    IF Position <= 0.0 THEN
        Position := 0.0;
        GateClosed := TRUE;
        GateOpen := FALSE;
        MotorRun := FALSE;
    END_IF
END_IF

(* Store position reading *)
Readings[ReadIndex] := Position;
ReadIndex := ReadIndex + 1;
IF ReadIndex > 9 THEN
    ReadIndex := 0;
END_IF

END_PROGRAM
