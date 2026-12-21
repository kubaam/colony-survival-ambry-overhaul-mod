using System;
using UnityEngine;

namespace AmbryColonists
{
    /// <summary>Re-encodes the game's delta-compressed NPC stream with replaced model types.</summary>
    public static class PacketRewriter
    {
        private const int KindMask = 248;
        private const int FlagRotation = 1;
        private const int FlagType = 2;
        private const int FlagSpeed = 4;

        /// <summary>The same colonist ID always gets the same variant.</summary>
        public static int VariantIndex(int npcID)
        {
            return (int)(unchecked((uint)npcID * 2654435761u) >> 30);
        }

        /// <summary>Where a colonist is shown instead of the middle of their block, or false to leave the update alone.</summary>
        public delegate bool Placer(int id, out Vector3 position, out Quaternion rotation);

        /// <summary>Returns the new length in <paramref name="dst"/>, or -1 when the packet layout is not recognised.</summary>
        public static int Rewrite(byte[] src, int length, int headerSize, Func<ushort, int, ushort> pick, Placer place, byte[] dst)
        {
            int r = headerSize;
            int w = 0;
            for (int i = 0; i < 3; i++)
            {
                SkipVariable(src, ref r);
            }
            Copy(src, 0, dst, ref w, r);
            int id = 0;
            ushort readType = 0;
            ushort writtenType = 0;
            byte readRotation = 0, writtenRotation = 0, readSpeed = 0, writtenSpeed = 0;
            while (r < length)
            {
                int header = src[r++];
                int kind = header & KindMask;
                if (kind == 0)
                {
                    if ((header & FlagType) != 0)
                    {
                        readType = ReadType(src, ref r);
                    }
                    int idStart = r;
                    id += ReadVariable(src, ref r);
                    ushort type = pick(readType, id);
                    int idLength = r - idStart;
                    int cellStart = r;
                    for (int i = 0; i < 3; i++)
                    {
                        SkipVariable(src, ref r);
                    }
                    int cellLength = r - cellStart;
                    readRotation = (header & FlagRotation) != 0 ? src[r++] : readRotation;
                    readSpeed = (header & FlagSpeed) != 0 ? src[r++] : readSpeed;
                    byte state = src[r++];
                    Vector3 position;
                    Quaternion rotation;
                    if (place != null && place(id, out position, out rotation))
                    {
                        dst[w++] = 8;
                        WriteType(dst, ref w, type);
                        Copy(src, idStart, dst, ref w, idLength);
                        WriteFloat(dst, ref w, position.x);
                        WriteFloat(dst, ref w, position.y);
                        WriteFloat(dst, ref w, position.z);
                        dst[w++] = Pack(rotation.x);
                        dst[w++] = Pack(rotation.y);
                        dst[w++] = Pack(rotation.z);
                        dst[w++] = Pack(rotation.w);
                        dst[w++] = readSpeed;
                        dst[w++] = state;
                        continue;
                    }
                    // Skipped updates carried values the client never saw, so every field is compared with the last one written.
                    dst[w++] = (byte)((type != writtenType ? FlagType : 0) | (readRotation != writtenRotation ? FlagRotation : 0) | (readSpeed != writtenSpeed ? FlagSpeed : 0));
                    if (type != writtenType)
                    {
                        writtenType = type;
                        WriteType(dst, ref w, type);
                    }
                    Copy(src, idStart, dst, ref w, idLength + cellLength);
                    if (readRotation != writtenRotation)
                    {
                        dst[w++] = writtenRotation = readRotation;
                    }
                    if (readSpeed != writtenSpeed)
                    {
                        dst[w++] = writtenSpeed = readSpeed;
                    }
                    dst[w++] = state;
                }
                else if (kind == 8)
                {
                    ushort type = ReadType(src, ref r);
                    int idStart = r;
                    id += ReadVariable(src, ref r);
                    dst[w++] = (byte)header;
                    WriteType(dst, ref w, pick(type, id));
                    r += 18;
                    Copy(src, idStart, dst, ref w, r - idStart);
                }
                else if (kind == 16 || kind == 24 || kind == 32)
                {
                    int start = r - 1;
                    id += ReadVariable(src, ref r);
                    for (int i = 0; kind == 32 && i < 3; i++)
                    {
                        SkipVariable(src, ref r);
                    }
                    Copy(src, start, dst, ref w, r - start);
                }
                else
                {
                    return -1;
                }
            }
            return r == length ? w : -1;
        }

        private static byte Pack(float part)
        {
            return (byte)((part + 1f) * 127f);
        }

        private static void WriteFloat(byte[] data, ref int w, float value)
        {
            byte[] bytes = BitConverter.GetBytes(value);
            Buffer.BlockCopy(bytes, 0, data, w, 4);
            w += 4;
        }

        private static void Copy(byte[] src, int start, byte[] dst, ref int w, int count)
        {
            Buffer.BlockCopy(src, start, dst, w, count);
            w += count;
        }

        private static void SkipVariable(byte[] data, ref int r)
        {
            while ((data[r++] & 0x80) != 0)
            {
            }
        }

        private static int ReadVariable(byte[] data, ref int r)
        {
            int result = 0;
            int shift = 0;
            byte b;
            do
            {
                b = data[r++];
                result |= (b & 0x7F) << shift;
                shift += 7;
            }
            while ((b & 0x80) != 0);
            return shift < 32 && (b & 0x40) != 0 ? result | (-1 << shift) : result;
        }

        private static ushort ReadType(byte[] data, ref int r)
        {
            int result = 0;
            int shift = 0;
            byte b;
            do
            {
                b = data[r++];
                result |= (b & 0x7F) << shift;
                shift += 7;
            }
            while ((b & 0x80) != 0);
            return (ushort)result;
        }

        private static void WriteType(byte[] data, ref int w, ushort value)
        {
            int rest = value;
            while (rest > 127)
            {
                data[w++] = (byte)(rest | 0x80);
                rest >>= 7;
            }
            data[w++] = (byte)rest;
        }
    }
}
