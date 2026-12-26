using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.CompilerServices;
using Imas.Data.Serialized;
using JetBrains.Annotations;
using OpenMLTD.MillionDance.Entities.Vmd;
using OpenMLTD.MillionDance.Entities.Extensions;
using OpenMLTD.MillionDance.Utilities;

namespace OpenMLTD.MillionDance.Core {
    partial class VmdCreator {

        [NotNull]
        public VmdMotion CreateLipSync([CanBeNull] ScenarioObject baseScenario, int formationNumber, bool ignoreSingControl, AppealType appealType) {
            VmdFacialFrame[] frames;

            if (ProcessFacialFrames && baseScenario != null) {
                frames = CreateLipSyncFrames(baseScenario, formationNumber, ignoreSingControl, appealType);
            } else {
                frames = null;
            }

            return new VmdMotion(ModelName, null, frames, null, null, null);
        }

        [NotNull]
        public VmdMotion CreateFacialExpressions([CanBeNull] ScenarioObject facialExpr, int formationNumber, AppealType appealType) {
            VmdFacialFrame[] frames;

            if (ProcessFacialFrames && facialExpr != null) {
                frames = CreateFacialExpressionFrames(facialExpr, formationNumber, appealType);
            } else {
                frames = null;
            }

            return new VmdMotion(ModelName, null, frames, null, null, null);
        }

        [NotNull, ItemNotNull]
        private VmdFacialFrame[] CreateLipSyncFrames([NotNull] ScenarioObject lipSync, int formationNumber, bool ignoreSingControl, AppealType appealType) {
            var frameList = new List<VmdFacialFrame>();

            // Select the route before looking up neighbouring mouth shapes. An
            // alternate ending can contain a vowel well after the normal close.
            var cues = lipSync.Scenario.Where(s => s.IsForAppeal(appealType)).ToArray();
            var lipSyncControls = OrderedControls(cues.Where(s => s.Type == ScenarioDataType.LipSync &&
                s.AbsoluteTime >= 0 && DoesLipCodeInfluenceLipMorph((LipCode)s.Param)));
            if (lipSyncControls.Length == 0) {
                return Array.Empty<VmdFacialFrame>();
            }

            var singControls = ignoreSingControl ? Array.Empty<EventScenarioData>()
                : OrderedControls(cues.Where(s => s.Type == ScenarioDataType.SingControl));
            var singControlTimes = singControls.Select(s => s.AbsoluteTime).ToArray();

            if (lipSyncControls[0].AbsoluteTime > 0) {
                AddSilenceFrame(frameList, 0);
            }

            for (var i = 0; i < lipSyncControls.Length; i++) {
                var sync = lipSyncControls[i];
                var currentTime = (float)sync.AbsoluteTime;
                var lipCode = (LipCode)sync.Param;
                if (lipCode == LipCode.Closed || !IsSingingAt(singControls, singControlTimes, sync.AbsoluteTime, formationNumber)) {
                    AddSilenceFrame(frameList, currentTime);
                    continue;
                }

                string morphName;
                switch (lipCode) {
                    case LipCode.A: morphName = "M_a"; break;
                    case LipCode.I: morphName = "M_i"; break;
                    case LipCode.U: morphName = "M_u"; break;
                    case LipCode.E: morphName = "M_e"; break;
                    case LipCode.O: morphName = "M_o"; break;
                    case LipCode.N: morphName = "M_n"; break;
                    default: throw new ArgumentOutOfRangeException(nameof(lipCode), lipCode, "Invalid lip code.");
                }

                var prevTime = i == 0 ? 0f : (float)lipSyncControls[i - 1].AbsoluteTime;
                frameList.Add(CreateFacialFrame(Math.Max(prevTime, currentTime - LipTransitionTime), morphName, 0));
                frameList.Add(CreateFacialFrame(currentTime, morphName, 1));

                if (i + 1 == lipSyncControls.Length) {
                    // Some appeals end on a vowel without an explicit close (54).
                    AddSilenceFrame(frameList, currentTime + LipTransitionTime);
                    break;
                }

                var nextTime = (float)lipSyncControls[i + 1].AbsoluteTime;
                if (nextTime - currentTime > LipTransitionTime) {
                    frameList.Add(CreateFacialFrame(nextTime - LipTransitionTime, morphName, 1));
                }
                frameList.Add(CreateFacialFrame(nextTime, morphName, 0));
            }

            return UniqueFacialFrames(frameList);
        }

        // A selected appeal overrides a shared cue at the same time, regardless
        // of file order. Within a layer, keep the last authored state.
        private static EventScenarioData[] OrderedControls(IEnumerable<EventScenarioData> cues) {
            return cues.GroupBy(c => c.AbsoluteTime)
                .Select(g => g.LastOrDefault(c => c.Layer != 0) ?? g.Last())
                .OrderBy(c => c.AbsoluteTime).ToArray();
        }

        private void AddSilenceFrame([NotNull, ItemNotNull] List<VmdFacialFrame> frameList, float currentTime) {
            frameList.Add(CreateFacialFrame(currentTime, "M_a", 0));
            frameList.Add(CreateFacialFrame(currentTime, "M_i", 0));
            frameList.Add(CreateFacialFrame(currentTime, "M_u", 0));
            frameList.Add(CreateFacialFrame(currentTime, "M_e", 0));
            frameList.Add(CreateFacialFrame(currentTime, "M_o", 0));
            frameList.Add(CreateFacialFrame(currentTime, "M_n", 0));
        }

        // Some codes influence lip morphs and make the character "moves" her mouth.
        // Other seem to have no direct effect on this. But they may be meta-controls. Who knows?
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        private static bool DoesLipCodeInfluenceLipMorph(LipCode code) {
            switch (code) {
                case LipCode.A:
                case LipCode.I:
                case LipCode.U:
                case LipCode.E:
                case LipCode.O:
                case LipCode.N:
                case LipCode.Closed:
                    return true;
                case LipCode.Control1:
                case LipCode.Control2:
                case LipCode.Control3:
                case LipCode.Control4:
                case LipCode.Control5:
                    return false;
                default:
                    throw new ArgumentOutOfRangeException(nameof(code), code, "Invalid lip code.");
            }
        }

        [NotNull, ItemNotNull]
        private VmdFacialFrame[] CreateFacialExpressionFrames([NotNull] ScenarioObject facialExpr, int formationNumber, AppealType appealType) {
            var frameList = new List<VmdFacialFrame>();

            var controls = OrderedControls(facialExpr.Scenario.Where(s => s.Type == ScenarioDataType.FacialExpression &&
                s.Idol == formationNumber - 1 && s.IsForAppeal(appealType)));

            var mappings = _conversionConfig.FacialExpressionMappings;
            var missing = new HashSet<int>();
            EventScenarioData previous = null;
            IReadOnlyDictionary<string, float> previousValues = null;

            foreach (var exp in controls) {
                var time = (float)exp.AbsoluteTime;
                if (!mappings.TryGetValue(exp.Param, out var values)) {
                    if (missing.Add(exp.Param)) {
                        Trace.TraceWarning("Facial expression key {0} is missing. Using the default expression.", exp.Param);
                    }
                    values = mappings[0];
                }

                var blinkChanged = previous != null && previous.EyeClosed != exp.EyeClosed;
                var expressionChanged = previous != null && previous.Param != exp.Param;
                if (blinkChanged || expressionChanged) {
                    var lastTime = (float)previous.AbsoluteTime;
                    var blinkStart = Math.Max(lastTime, time - HalfEyeBlinkTime);
                    var expressionStart = Math.Max(lastTime, time - FacialExpressionTransitionTime);

                    if (blinkChanged) {
                        frameList.Add(CreateFacialFrame(blinkStart, "E_metoji_r", previous.EyeClosed ? 1 : 0));
                        frameList.Add(CreateFacialFrame(blinkStart, "E_metoji_l", previous.EyeClosed ? 1 : 0));
                    }
                    foreach (var kv in previousValues) {
                        if (EyesFilteredMorphs.Contains(kv.Key)) {
                            continue;
                        }
                        var eye = EyesAffectedMorphs.Contains(kv.Key);
                        if (expressionChanged || eye) {
                            var start = eye && blinkChanged ? blinkStart : expressionStart;
                            frameList.Add(CreateFacialFrame(start, kv.Key, eye && previous.EyeClosed ? 0 : kv.Value));
                        }
                    }
                }

                // Explicit zeros prevent a wink interpolating through a blink. Cross-fade both
                // eyelid shapes on the same frames so the lid cannot be closed twice.
                frameList.Add(CreateFacialFrame(time, "E_metoji_r", exp.EyeClosed ? 1 : 0));
                frameList.Add(CreateFacialFrame(time, "E_metoji_l", exp.EyeClosed ? 1 : 0));
                foreach (var kv in values) {
                    if (!EyesFilteredMorphs.Contains(kv.Key)) {
                        var suppress = exp.EyeClosed && EyesAffectedMorphs.Contains(kv.Key);
                        frameList.Add(CreateFacialFrame(time, kv.Key, suppress ? 0 : kv.Value));
                    }
                }

                previous = exp;
                previousValues = values;
            }

            return UniqueFacialFrames(frameList);
        }

        // Adjacent syllables can set two different weights for one key at the same frame.
        private static VmdFacialFrame[] UniqueFacialFrames(List<VmdFacialFrame> frames) {
            return frames.GroupBy(f => (f.FacialExpressionName, f.FrameIndex))
                .Select(g => g.Last()).OrderBy(f => f.FrameIndex).ToArray();
        }

        [NotNull]
        private VmdFacialFrame CreateFacialFrame(float time, [NotNull] string mltdTruncMorphName, float value) {
            var n = (int)(time * FrameRate.Mltd);
            int frameIndex;

            if (_conversionConfig.Transform60FpsTo30Fps) {
                frameIndex = n / 2;
            } else {
                frameIndex = n;
            }

            string expressionName;

            if (_conversionConfig.TranslateFacialExpressionNamesToMmd) {
                expressionName = MorphUtils.LookupMorphName(mltdTruncMorphName);
            } else {
                expressionName = mltdTruncMorphName;
            }

            var frame = new VmdFacialFrame(frameIndex, expressionName);
            frame.Weight = value;

            return frame;
        }

        private static bool IsSingingAt([NotNull, ItemNotNull] EventScenarioData[] singControls, [NotNull] double[] singControlTimes, double lipSyncTime, int formationNumber) {
            const bool isSingingByDefault = true;

            Debug.Assert(singControls.Length == singControlTimes.Length);

            var muteControlPointCount = singControls.Length;

            if (muteControlPointCount == 0) {
                // In general, this case shouldn't happen.
                return isSingingByDefault;
            }

            var index = Array.BinarySearch(singControlTimes, lipSyncTime);
            EventScenarioData control;

            if (index >= 0) {
                control = singControls[index];
            } else {
                index = ~index;

                // MSDN:
                // If value is not found and value is less than one or more elements in array,
                // the negative number returned is the bitwise complement of the index of the
                // first element that is larger than value. If value is not found and value is
                // greater than all elements in array, the negative number returned is the
                // bitwise complement of (the index of the last element plus 1).
                if (index == 0) {
                    // lipSyncTime is earlier than the first control point
                    return isSingingByDefault;
                } else {
                    // index points to the next control point (maybe it does not exist, i.e.
                    // index equals the array length), and we should take the one before that.
                    control = singControls[index - 1];
                }
            }

            var isSinging = control.IsSinging;
            Debug.Assert(isSinging.Length >= formationNumber);

            return isSinging[formationNumber - 1];
        }

        [NotNull, ItemNotNull]
        private static readonly HashSet<string> EyesFilteredMorphs = new HashSet<string> {
            "E_metoji_l",
            "E_metoji_r",
        };

        // Used to skip generating animation frame while eyes are closed.
        [NotNull, ItemNotNull]
        private static readonly HashSet<string> EyesAffectedMorphs = new HashSet<string> {
            "E_wink_l",
            "E_wink_r",
            "E_open_l",
            "E_open_r",
        };

        private const float LipTransitionTime = 0.1f;

        // Wikipedia:
        // The duration of a blink is on average 100–150 milliseconds according to UCL researcher and
        // between 100–400 ms according to the Harvard Database of Useful Biological Numbers.
        //
        // Since we should consider both 30fps and 60fps, the minimum resolution for halfEyeBlinkTime is
        // 1/30s (0.0333s).
        private const float HalfEyeBlinkTime = 0.120f / 2;

        private const float FacialExpressionTransitionTime = 0.1f;

        private enum LipCode {

            A = 0,

            I = 1,

            U = 2,

            E = 3,

            O = 4,

            N = 50,

            Closed = 54,

            // Control codes(?) below

            // アライブファクター (alivef) idol 1 at frame 5481 @60fps, kind of... interpolation(?) between "わ" and "た"
            Control1 = 55,

            // アライブファクター (alivef) idol 2 at frame 1383 @60fps, during the pronunciation of "ち"
            Control2 = 56,

            // アライブファクター (alivef) idol 1 at frame 6207 @60fps, pronouncing "す"
            Control3 = 57,

            // s03tmg also uses 58 and 59 between vowel keys. Treat these like other transition cues.
            Control4 = 58,

            Control5 = 59,

        }

    }
}
